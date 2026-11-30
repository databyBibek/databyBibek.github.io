"""File, XML and rendition bounds shared by the document adapters."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePosixPath
import posixpath
import stat
import zipfile

from document_intake.contracts import ExtractionError


@dataclass(frozen=True)
class Limits:
    input_bytes: int = 8 * 1024**2
    archive_bytes: int = 24 * 1024**2
    part_bytes: int = 2 * 1024**2
    archive_members: int = 1024
    blocks: int = 10000
    cells: int = 30000
    output_chars: int = 1_000_000
    pages: int = 200
    pdf_timeout: float = 10


def xml_tree(data):
    try:
        from defusedxml.ElementTree import fromstring
    except ImportError as error:
        raise ExtractionError("xml_dependency_unavailable") from error
    return fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)


class Package:
    def __init__(self, data, limits):
        self.archive = zipfile.ZipFile(BytesIO(data))
        self.limits = limits

    def __enter__(self):
        try:
            members = self.archive.infolist()
            if len(members) > self.limits.archive_members or sum(m.file_size for m in members) > self.limits.archive_bytes:
                raise ExtractionError("archive_limit")
            seen = set()
            for item in members:
                name = item.filename
                parts = name.rstrip("/").split("/")
                mode = item.external_attr >> 16
                if (name.casefold() in seen or name != item.orig_filename or "\\" in name
                        or any(part in ("", ".", "..") or ":" in part for part in parts)
                        or stat.S_ISLNK(mode)):
                    raise ExtractionError("unsafe_archive_member")
                seen.add(name.casefold())
                if item.flag_bits & 1:
                    raise ExtractionError("encrypted_document")
                if (item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                        or item.file_size > self.limits.part_bytes
                        or item.file_size > 100 * max(1, item.compress_size)):
                    raise ExtractionError("archive_limit")
                if "vbaproject" in name.casefold() or "/activex/" in name.casefold():
                    raise ExtractionError("active_office_content")
            self.names = frozenset(self.archive.namelist())
            return self
        except BaseException:
            self.archive.close()
            raise

    def __exit__(self, *args):
        self.archive.close()

    def xml(self, name):
        with self.archive.open(name) as stream:
            data = stream.read(self.limits.part_bytes + 1)
        if len(data) > self.limits.part_bytes:
            raise ExtractionError("archive_limit")
        return xml_tree(data)

    def relations(self, source):
        directory, name = posixpath.split(source)
        result = {}
        for relation in self.xml(posixpath.join(directory, "_rels", name + ".rels")):
            target = relation.attrib["Target"]
            mode = relation.get("TargetMode", "Internal")
            if (mode != "Internal" or "//" in target or "\\" in target or ":" in target
                    or any(char in target for char in ("?", "#", "%"))):
                continue
            resolved = posixpath.normpath(target[1:] if target.startswith("/") else posixpath.join(directory, target))
            if resolved.startswith("../") or PurePosixPath(resolved).is_absolute():
                raise ExtractionError("unsafe_office_relationship")
            if relation.attrib["Id"] in result:
                raise ExtractionError("invalid_office_relationship")
            result[relation.attrib["Id"]] = (resolved, relation.attrib["Type"])
        return result


def bounded(blocks, limits):
    collected = []
    characters = cells = 0
    for block in blocks:
        collected.append(block)
        values = [value for row in block.rows for value in row]
        cells += len(values) + len(block.cells)
        characters += len(block.text) + sum(map(len, values))
        characters += sum(len(cell.value) + len(cell.formula or "") for cell in block.cells)
        if len(collected) > limits.blocks or cells > limits.cells or characters > limits.output_chars:
            raise ExtractionError("rendition_limit")
    return tuple(collected)
