"""Process-isolated PDF parsing entry point. Outputs only to its private parent."""

import io
import json
import logging
import resource
import sys


def result(max_bytes, max_pages, max_chars, max_blocks):
    # Apply parser quotas before reading or importing third-party code.
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    logging.disable(logging.CRITICAL)
    try:
        from pypdf import PdfReader
    except ImportError:
        return {"error": "pdf_dependency_unavailable"}

    data = sys.stdin.buffer.read(max_bytes + 1)
    if len(data) > max_bytes:
        return {"error": "input_limit"}
    pdf = PdfReader(io.BytesIO(data), strict=True)
    if pdf.is_encrypted:
        return {"error": "encrypted_document"}
    if len(pdf.pages) > max_pages:
        return {"error": "rendition_limit"}

    flags = set()
    documents = []
    names = pdf.root_object.get("/Names")
    if names and names.get_object().get("/EmbeddedFiles"):
        flags.add("embedded_media_review")
    if (pdf.root_object.get("/OpenAction") or pdf.root_object.get("/AA")
            or (names and names.get_object().get("/JavaScript"))):
        flags.add("active_pdf_content_ignored")

    outlines = []
    size = 0
    pending = [(1, iter(pdf.outline))]
    while pending:
        level, entries = pending[-1]
        entry = next(entries, None)
        if entry is None:
            pending.pop()
            continue
        if isinstance(entry, list):
            if level == 32:
                return {"error": "structure_limit"}
            pending.append((level + 1, iter(entry)))
            continue
        page = pdf.get_destination_page_number(entry)
        if page is None or not 0 <= page < len(pdf.pages):
            flags.add("outline_reference_review")
            continue
        title = entry.title
        size += len(title)
        if size > max_chars or len(outlines) >= max_blocks:
            return {"error": "rendition_limit"}
        outlines.append((page + 1, level, title))
    for page in pdf.pages:
        text = page.extract_text()
        size += len(text)
        if size > max_chars:
            return {"error": "rendition_limit"}
        resources = page.get("/Resources")
        objects = resources.get_object().get("/XObject") if resources else None
        image = bool(objects and any(node.get_object().get("/Subtype") == "/Image"
                                     for node in objects.get_object().values()))
        annotation = any(item.get_object().get("/Subtype") in ("/RichMedia", "/Movie", "/Sound", "/FileAttachment")
                         for item in page.get("/Annots", ()))
        if image or annotation:
            flags.add("embedded_media_review")
        if not text.strip():
            flags.add("ocr_required" if image else "textless_page_review")
        documents.append(text)
    return {"pages": documents, "outlines": outlines, "review": sorted(flags)}


if __name__ == "__main__":
    try:
        data = result(*(int(value) for value in sys.argv[1:]))
    except MemoryError:
        data = {"error": "pdf_resource_limit"}
    except Exception:
        data = {"error": "invalid_pdf"}
    json.dump(data, sys.stdout, ensure_ascii=True)
