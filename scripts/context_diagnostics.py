"""Aggregate availability and transfer of structural classification context."""

from collections import Counter
from functools import lru_cache

from knowledge_classifier import GENERIC_HEADINGS, normalize
from knowledge_segmenter import heading_level
from knowledge_topics import is_generic_heading


def print_context_diagnostics(classifier, documents, segments, units, paths, baseline):
    recognized = lru_cache(maxsize=None)(classifier.heading_topics)
    extraction = Counter()
    for document in documents:
        extraction["documents"] += 1
        title = document.get("title", "")
        extraction["documents_with_title"] += bool(normalize(title))
        extraction["documents_with_recognized_title"] += bool(recognized(title))
        extraction["inline_only_paragraphs"] += document["statistics"].get("inline_only_paragraphs", 0)
        extraction["all_extracted_headings"] += document["statistics"]["headings"]

        for tab in document["tabs"]:
            extraction["tabs"] += 1
            names = tab.get("path", [])
            extraction["tabs_with_path"] += bool(names and all(normalize(name) for name in names))
            extraction["nested_tabs"] += len(names) > 1
            extraction["tabs_with_default_leaf_name"] += bool(names and normalize(names[-1]) in ("main", "untitled"))
            extraction["tabs_with_recognized_leaf"] += bool(names and recognized(names[-1]))
            extraction["tabs_with_recognized_ancestor_name"] += any(recognized(name) for name in names[:-1])
            levels = []
            seen_heading = False
            for block in tab["content"]:
                if block["type"] != "heading":
                    if block["type"] == "paragraph" and not seen_heading:
                        extraction["text_paragraphs_before_first_heading"] += 1
                    continue
                seen_heading = True
                extraction["structural_headings"] += 1
                extraction["generic_structural_headings"] += normalize(block["text"]) in GENERIC_HEADINGS
                extraction["numbered_generic_headings"] += (
                    is_generic_heading(block["text"]) and normalize(block["text"]) not in GENERIC_HEADINGS
                )
                extraction["recognized_structural_headings"] += bool(recognized(block["text"]))
                level = heading_level(block["style"])
                while levels and levels[-1] >= level:
                    levels.pop()
                expected = max(1, levels[-1] + 1) if levels else 1
                extraction["structural_heading_level_gaps"] += level > expected
                levels.append(level)
            extraction["tabs_without_structural_headings"] += not seen_heading

    segment_counts = Counter()
    for segment in segments:
        segment_counts["segments"] += 1
        segment_counts["with_document_title"] += bool(normalize(segment["source_document_title"]))
        segment_counts["with_tab_path"] += bool(segment["tab_path"])
        segment_counts["with_heading"] += bool(segment["heading_path"])
        segment_counts["with_parent_heading"] += len(segment["heading_path"]) > 1
        occurrence = paths.get(segment["segment_id"])
        segment_counts["with_verified_occurrence"] += bool(occurrence and occurrence[2])
        segment_counts["with_recognized_leaf"] += bool(
            segment["heading_path"] and recognized(segment["heading_path"][-1])
        )

    unit_counts = Counter()
    stages = (("Extraction", extraction, (
        "documents", "documents_with_title", "documents_with_recognized_title", "tabs", "tabs_with_path",
        "nested_tabs", "tabs_with_default_leaf_name", "tabs_with_recognized_leaf",
        "tabs_with_recognized_ancestor_name", "tabs_without_structural_headings",
        "all_extracted_headings", "structural_headings", "recognized_structural_headings",
        "generic_structural_headings", "numbered_generic_headings", "structural_heading_level_gaps",
        "text_paragraphs_before_first_heading", "inline_only_paragraphs",
    )), ("Segmentation", segment_counts, (
        "segments", "with_document_title", "with_tab_path", "with_heading", "with_parent_heading",
        "with_verified_occurrence", "with_recognized_leaf",
    )), ("Consolidation", unit_counts, (
        "units", "with_document_title", "with_tab_path", "with_parent_heading", "sections",
        "sections_with_heading", "sections_with_verified_occurrence", "multi_section_units",
    )))

    unclassified = {reason: Counter() for reason in ("no_evidence", "weak_evidence", "context_only")}
    corroboration = Counter()
    for unit, decision in zip(units, baseline, strict=True):
        heading_paths = [section["heading_path"] for section in unit["sections"]]
        ancestors = [heading for path in heading_paths for heading in path[:-1]]
        tab_path = unit["tab_path"]
        unit_counts["units"] += 1
        unit_counts["with_document_title"] += bool(normalize(unit["source_document_title"]))
        unit_counts["with_tab_path"] += bool(tab_path)
        unit_counts["with_parent_heading"] += bool(unit["parent_heading_path"])
        unit_counts["sections"] += len(heading_paths)
        unit_counts["sections_with_heading"] += sum(bool(path) for path in heading_paths)
        unit_counts["sections_with_verified_occurrence"] += sum(
            bool(paths.get(section["segment_id"], ("", 0, ()))[2]) for section in unit["sections"]
        )
        unit_counts["multi_section_units"] += len(heading_paths) > 1
        if decision.status == "classified":
            evidence = decision.candidates[0].evidence
            corroboration["accepted_with_tab_evidence"] += "tab" in evidence
            corroboration["accepted_with_document_title_evidence"] += "document_title" in evidence
            corroboration["accepted_with_parent_heading_evidence"] += "parent_heading" in evidence
        if decision.status == "unclassified":
            counts = unclassified[decision.reason]
            counts["units"] += 1
            counts["with_structural_heading"] += any(bool(path) for path in heading_paths)
            counts["short_units"] += decision.short
            counts["with_generic_leaf"] += any(bool(path) and normalize(path[-1]) in GENERIC_HEADINGS
                                               for path in heading_paths)
            counts["with_recognized_any_parent_heading"] += any(recognized(heading) for heading in ancestors)
            counts["with_recognized_immediate_parent"] += any(
                len(path) > 1 and bool(recognized(path[-2])) for path in heading_paths
            )
            counts["short_with_generic_leaf_and_recognized_immediate_parent"] += (
                decision.short and any(len(path) > 1 and normalize(path[-1]) in GENERIC_HEADINGS
                                       and bool(recognized(path[-2])) for path in heading_paths)
            )
            counts["with_recognized_tab_ancestor"] += any(recognized(name) for name in tab_path[:-1])
            counts["with_recognized_tab_leaf"] += bool(tab_path and recognized(tab_path[-1]))
            counts["with_recognized_title"] += bool(recognized(unit["source_document_title"]))

    print("\nContext availability by stage (counts only)")
    for stage, counts, labels in stages:
        for label in labels:
            print(f"{stage} {label}: {counts[label]}")
    for label in ("accepted_with_tab_evidence", "accepted_with_document_title_evidence",
                  "accepted_with_parent_heading_evidence"):
        print(f"Classification {label}: {corroboration[label]}")
    for reason, counts in unclassified.items():
        for label in (
            "units", "short_units", "with_structural_heading", "with_generic_leaf",
            "with_recognized_any_parent_heading", "short_with_generic_leaf_and_recognized_immediate_parent",
            "with_recognized_immediate_parent", "with_recognized_tab_ancestor",
            "with_recognized_tab_leaf", "with_recognized_title",
        ):
            print(f"Classification {reason} {label}: {counts[label]}")
