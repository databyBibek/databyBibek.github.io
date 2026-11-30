"""In-memory document routing for trusted callers and untrusted file bytes."""

import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys

from document_intake.contracts import (
    Block, Document, ExtractionError, Field, Lines, Page, Sheet, SheetsReader, Slide, SlidesReader,
)
from document_intake.guards import Limits, Package, bounded, xml_tree
from document_intake.office import excel, format_of, sheet_block, slides, word


OFFICE = {"docx": word, "xlsx": excel, "pptx": slides}
CODE_SUFFIXES = {".py", ".js", ".ts", ".sh", ".go", ".java", ".rb", ".c", ".cpp", ".sql", ".rs"}
CONFIG_SUFFIXES = {".ini", ".cfg", ".conf", ".yaml", ".yml", ".toml", ".env"}
TEXT_HINTS = {"text/csv": ".csv", "application/json": ".json", "application/xml": ".xml",
              "text/xml": ".xml", "text/markdown": ".md"}
MEDIA_PART = re.compile(r"(?:^|/)(?:media|embeddings)/")
MAX_DEPTH = 64


def _source(source):
    if any(not isinstance(part, str) or not 1 <= len(part.strip()) <= 512
           for part in (source.provider, source.identifier, source.revision)):
        raise ExtractionError("invalid_source")


def _unique_json(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ExtractionError("duplicate_json_key")
    return result


def _reject_json_constant(value):
    raise ExtractionError("invalid_json_constant")


class _JsonNumber(str):
    """Retain the exact number lexeme and distinguish it from a string."""


def _json_blocks(text):
    root = json.loads(text, object_pairs_hook=_unique_json, parse_constant=_reject_json_constant,
                      parse_float=_JsonNumber, parse_int=_JsonNumber)
    pending = [((), root)]
    while pending:
        path, value = pending.pop()
        if len(path) > MAX_DEPTH:
            raise ExtractionError("structure_limit")
        if isinstance(value, dict) and value:
            pending.extend(((*path, key), item) for key, item in reversed(value.items()))
        elif isinstance(value, list) and value:
            pending.extend(((*path, index), item) for index, item in reversed(list(enumerate(value))))
        else:
            kind = {
                _JsonNumber: "number", str: "string", bool: "boolean",
                type(None): "null", list: "empty_array", dict: "empty_object",
            }[type(value)]
            yield Block(kind, Field(path), value if isinstance(value, str) else json.dumps(value))


def _xml_blocks(data):
    root = xml_tree(data)
    pending = [((root.tag, 1), root)]
    while pending:
        path, node = pending.pop()
        if len(path) > MAX_DEPTH * 2:
            raise ExtractionError("structure_limit")
        yield Block("element", Field(path), node.text or "")
        for name, value in node.attrib.items():
            yield Block("attribute", Field((*path, "@" + name)), value)
        if node.tail and node.tail.strip():
            yield Block("element_tail", Field((*path, "#tail")), node.tail)
        pending.extend(((*path, child.tag, index), child)
                       for index, child in reversed(list(enumerate(node, 1))))


def _csv_rows(text, limits, *, declared):
    if "," not in text and not declared:
        return None
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows = []
    cells = 0
    try:
        for row in reader:
            if not row:
                continue
            if not declared and rows and len(row) != len(rows[0]):
                return None
            if declared and rows and len(row) != len(rows[0]):
                raise ExtractionError("inconsistent_csv_width")
            if not declared and len(row) < 2:
                return None
            cells += len(row)
            if cells > limits.cells:
                if not declared:
                    return None
                raise ExtractionError("rendition_limit")
            rows.append(tuple(row))
    except csv.Error as error:
        if declared:
            raise ExtractionError("invalid_csv") from error
        return None
    if (declared and rows) or len(rows) >= 2:
        return Block("table", Lines(1, max(1, reader.line_num)), rows=tuple(rows))
    return None


def _markdown(lines):
    segment_start = 1
    segment = []
    fence = None
    for number, line in enumerate(lines, 1):
        stripped = line.lstrip()
        marker = re.match(r"(`{3,}|~{3,})", stripped)
        heading = re.match(r" {0,3}(#{1,6})[ \t]+(.+)", line) if fence is None else None
        if heading:
            if segment:
                yield Block("text", Lines(segment_start, number - 1), "\n".join(segment))
            yield Block("heading", Lines(number, number), heading[2], level=len(heading[1]))
            segment = []
            segment_start = number + 1
        else:
            segment.append(line)
            if marker:
                token = marker[1]
                if fence is None:
                    fence = token
                elif token[0] == fence[0] and len(token) >= len(fence) and stripped[len(token):].strip() == "":
                    fence = None
    if segment:
        yield Block("text", Lines(segment_start, len(lines)), "\n".join(segment))


def _text(data, filename, mime_hint, limits):
    # Hints refine indistinguishable text families after UTF-8 and grammar checks.
    suffix = Path(filename).suffix.lower() if filename else ""
    if filename and Path(filename).name == ".env":
        suffix = ".env"
    suffix = TEXT_HINTS.get(mime_hint, suffix)
    text = data.decode("utf-8-sig")
    if any((ord(char) < 32 and char not in "\t\n\r") or ord(char) == 127 for char in text):
        raise ExtractionError("unsupported_binary_format")
    stripped = text.lstrip()
    plain_technical = suffix in CODE_SUFFIXES | CONFIG_SUFFIXES
    if suffix == ".json" or (not plain_technical and stripped.startswith(("{", "["))):
        if len(data) > limits.part_bytes:
            raise ExtractionError("structured_input_limit")
        return "json", _json_blocks(text), set()
    if suffix == ".xml" or (stripped.startswith("<") and not plain_technical and suffix not in (".md", ".markdown")):
        if len(data) > limits.part_bytes:
            raise ExtractionError("structured_input_limit")
        return "xml", _xml_blocks(data), set()
    if suffix == ".csv":
        table = _csv_rows(text, limits, declared=True)
        if table is None:
            raise ExtractionError("invalid_csv")
        return "csv", (table,), set()
    if suffix in (".md", ".markdown") or (not suffix and re.search(r"(?m)^#{1,6} ", text)):
        return "markdown", _markdown(text.splitlines()), set()
    if suffix not in CODE_SUFFIXES | CONFIG_SUFFIXES:
        table = _csv_rows(text, limits, declared=False)
        if table is not None:
            return "csv", (table,), set()
    kind = "code" if suffix in CODE_SUFFIXES else "configuration" if suffix in CONFIG_SUFFIXES else "text"
    # Preserve line endings and indentation for source and configuration evidence.
    return kind, (Block(kind, Lines(1, max(1, len(text.splitlines()))), text),), set()


def _pdf(data, limits):
    worker = Path(__file__).with_name("_pdf_worker.py")
    try:
        process = subprocess.run(
            [sys.executable, "-I", str(worker), str(limits.input_bytes), str(limits.pages), str(limits.output_chars), str(limits.blocks)],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=limits.pdf_timeout, check=False, env={"LC_ALL": "C"},
        )
    except subprocess.TimeoutExpired as error:
        raise ExtractionError("pdf_timeout") from error
    if process.returncode != 0:
        raise ExtractionError("pdf_worker_failed")
    report = json.loads(process.stdout)
    if "error" in report:
        raise ExtractionError(report["error"])
    def blocks():
        outlines = {}
        for page, level, title in report["outlines"]:
            outlines.setdefault(page, []).append((level, title))
        for number, text in enumerate(report["pages"], 1):
            yield from (Block("heading", Page(number), title, level=level)
                        for level, title in outlines.get(number, ()))
            yield Block("page", Page(number), text)
    return "pdf", blocks(), set(report["review"])


class DocumentExtractor:
    def __init__(self, limits=Limits()):
        if any(value <= 0 for value in vars(limits).values()):
            raise ValueError("Document limits must be positive.")
        self.limits = limits

    def extract(self, source, payload, *, filename="", mime_hint=""):
        _source(source)
        if not isinstance(payload, bytes) or not payload:
            raise ExtractionError("invalid_input")
        if len(payload) > self.limits.input_bytes:
            raise ExtractionError("input_limit")
        try:
            if payload.startswith(b"%PDF-"):
                kind, blocks, review = _pdf(payload, self.limits)
            elif payload.startswith((b"PK\x03\x04", b"PK\x05\x06")):
                with Package(payload, self.limits) as package:
                    kind = format_of(package)
                    review = {"layout_and_metadata_review"}
                    if any(MEDIA_PART.search(name) for name in package.names):
                        review.add("embedded_media_review")
                    blocks = bounded(OFFICE[kind](package), self.limits)
            elif payload.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):
                raise ExtractionError("legacy_or_encrypted_office")
            else:
                kind, blocks, review = _text(payload, filename, mime_hint, self.limits)
            units = bounded(blocks, self.limits)
        except ExtractionError:
            raise
        except Exception:
            # XML and third-party exceptions can include source text and filenames.
            raise ExtractionError("invalid_document") from None
        if not units:
            review.add("no_text_extracted")
        return Document(source, kind, units, frozenset(review), hashlib.sha256(payload).hexdigest())

    def google_sheets(self, expected, reader: SheetsReader):
        _source(expected)
        try:
            snapshot = reader.read(expected)
            if snapshot.source != expected:
                raise ExtractionError("source_revision_mismatch")
            if len(snapshot.sheets) > self.limits.pages:
                raise ExtractionError("rendition_limit")
            seen = set()
            blocks = []
            cells = 0
            for sheet in snapshot.sheets:
                if not isinstance(sheet, Sheet) or sheet.name in seen:
                    raise ExtractionError("invalid_sheets_snapshot")
                seen.add(sheet.name)
                cells += len(sheet.cells)
                if cells > self.limits.cells:
                    raise ExtractionError("rendition_limit")
                blocks.append(sheet_block(sheet.name, sheet.cells))
            return Document(expected, "google_sheets", bounded(blocks, self.limits))
        except ExtractionError:
            raise
        except Exception:
            raise ExtractionError("invalid_sheets_snapshot") from None

    def google_slides(self, expected, reader: SlidesReader):
        _source(expected)
        try:
            snapshot = reader.read(expected)
            if snapshot.source != expected:
                raise ExtractionError("source_revision_mismatch")
            if len(snapshot.slides) > self.limits.pages:
                raise ExtractionError("rendition_limit")
            def observed():
                for number, slide in enumerate(snapshot.slides, 1):
                    for block in slide:
                        if (not isinstance(block, Block) or not isinstance(block.location, Slide)
                                or block.location.number != number or block.location.shape < 0):
                            raise ExtractionError("invalid_slides_provenance")
                        yield block
            review = frozenset({"embedded_media_review"}) if snapshot.has_media else frozenset()
            return Document(expected, "google_slides", bounded(observed(), self.limits), review)
        except ExtractionError:
            raise
        except Exception:
            raise ExtractionError("invalid_slides_snapshot") from None
