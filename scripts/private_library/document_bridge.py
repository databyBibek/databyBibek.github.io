"""Explicit, offline bridge from a C.4 rendition to a leased C.1 revision."""

from dataclasses import asdict
import json

from document_intake import contracts as document
from private_library import contracts as registry


PROJECTION_VERSION = "registry-document-v1"


def _location(location):
    match location:
        case document.Page(number):
            return registry.Page(number)
        case document.Section(section, block):
            return registry.DocumentSection(section, block)
        case document.Slide(number, shape):
            return registry.Slide(number, shape)
        case document.Range(sheet, a1):
            return registry.SheetRange(sheet, a1)
        case document.Lines(first, last):
            return registry.DocumentLines(first, last)
        case document.Field(path):
            return registry.StructuredField(path)
        case _:
            raise ValueError("Unsupported document provenance.")


def project_document(lease: registry.Lease, rendition: document.Document) -> registry.Extraction:
    """Prepare a storage projection; the registry independently authorizes completion."""
    actual = rendition.source
    if (actual.provider, actual.identifier, actual.revision) != (
        lease.identity.provider, lease.identity.file_id, lease.revision
    ):
        raise ValueError("Document rendition does not match the leased revision.")

    # A layout-only advisory does not make directly extracted text uncertain.
    review = rendition.review - {"layout_and_metadata_review"}
    units = []
    for index, block in enumerate(rendition.blocks, 1):
        if block.rows or block.cells:
            text = json.dumps(
                {"rows": block.rows, "cells": [asdict(cell) for cell in block.cells]},
                ensure_ascii=False, separators=(",", ":"),
            )
        else:
            text = block.text
        if not text.strip():
            continue
        key = f"{index}:{block.kind}"
        if block.level is not None:
            key += f":level-{block.level}"
        units.append(registry.KnowledgeUnit(
            key, text, _location(block.location), "uncertain" if review else "usable",
        ))
    if not units:
        raise ValueError("Document rendition has no storable evidence.")
    return registry.Extraction(
        lease.identity, lease.revision, f"{rendition.extractor_version}+{PROJECTION_VERSION}",
        tuple(units), rendition.exact_sha256,
    )
