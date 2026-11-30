
"""
Data by Bibek - Knowledge Consolidation Engine

Consolidates structurally related knowledge segments
while preserving content, hierarchy and traceability.
"""

import hashlib
import json
from collections import Counter


# Consolidation configuration

MIN_UNIT_WORDS = 300
TARGET_UNIT_WORDS = 800
MAX_UNIT_WORDS = 1200


def generate_hash(value):
    """Generate a SHA-256 fingerprint."""

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def get_group_key(segment):
    """Identify the structural parent of a segment."""

    heading_path = segment.get("heading_path", [])

    if len(heading_path) > 1:
        parent_path = heading_path[:-1]
    else:
        parent_path = heading_path

    return (
        segment["source_document_id"],
        segment.get("tab_id", ""),
        tuple(parent_path),
    )


def create_knowledge_unit(segments):
    """Create a consolidated unit with source traceability."""

    first = segments[0]

    segment_ids = [
        segment["segment_id"]
        for segment in segments
    ]

    sections = []

    for segment in segments:

        sections.append({
            "segment_id": segment["segment_id"],
            "heading_path": segment.get("heading_path", []),
            "section_number": segment["section_number"],
            "content": segment["content"],
            "word_count": segment["word_count"],
            "content_hash": segment["content_hash"],
        })

    content = "\n\n".join(
        section["content"]
        for section in sections
    )

    identity = json.dumps(
        segment_ids,
        ensure_ascii=False,
    )

    fingerprint = json.dumps(
        sections,
        ensure_ascii=False,
        sort_keys=True,
    )

    return {
        "unit_id": generate_hash(identity)[:24],
        "source_document_id": first["source_document_id"],
        "source_document_title": first.get(
            "source_document_title", ""
        ),
        "tab_id": first.get("tab_id", ""),
        "tab_path": first.get("tab_path", []),
        "parent_heading_path": list(
            get_group_key(first)[2]
        ),
        "segment_ids": segment_ids,
        "segment_count": len(segments),
        "sections": sections,
        "content": content,
        "word_count": len(content.split()),
        "content_hash": generate_hash(fingerprint),
    }


def consolidate_knowledge(segments):
    """Combine consecutive structurally related segments."""

    units = []

    buffer = []
    buffer_words = 0
    current_group = None

    def flush_buffer():

        nonlocal buffer
        nonlocal buffer_words

        if buffer:

            units.append(
                create_knowledge_unit(buffer)
            )

        buffer = []
        buffer_words = 0

    for segment in segments:

        group = get_group_key(segment)
        words = segment["word_count"]

        if words > MAX_UNIT_WORDS:
            raise ValueError(
                "Source segment exceeds maximum size."
            )

        # Never combine different structural groups.

        if buffer and group != current_group:
            flush_buffer()

        # Respect the maximum unit size.

        if buffer and (
            buffer_words + words > MAX_UNIT_WORDS
        ):
            flush_buffer()

        current_group = group

        buffer.append(segment)
        buffer_words += words

        # Complete the unit when the target is reached.

        if buffer_words >= TARGET_UNIT_WORDS:
            flush_buffer()

    # Preserve remaining knowledge.

    flush_buffer()

    validate_consolidation(
        segments,
        units,
    )

    return units


def validate_consolidation(segments, units):
    """Verify content preservation and unit integrity."""

    original_ids = [
        segment["segment_id"]
        for segment in segments
    ]

    consolidated_ids = [
        segment_id
        for unit in units
        for segment_id in unit["segment_ids"]
    ]

    if len(original_ids) != len(set(original_ids)):
        raise RuntimeError(
            "Duplicate source segment IDs detected."
        )

    if original_ids != consolidated_ids:
        raise RuntimeError(
            "Segment loss, duplication or reordering detected."
        )

    original_words = sum(
        segment["word_count"]
        for segment in segments
    )

    consolidated_words = sum(
        unit["word_count"]
        for unit in units
    )

    if original_words != consolidated_words:
        raise RuntimeError(
            "Word count mismatch detected."
        )

    original_sections = [
        (
            segment["segment_id"],
            segment["content"],
            segment.get("heading_path", []),
            segment["content_hash"],
        )
        for segment in segments
    ]

    consolidated_sections = [
        (
            section["segment_id"],
            section["content"],
            section["heading_path"],
            section["content_hash"],
        )
        for unit in units
        for section in unit["sections"]
    ]

    if original_sections != consolidated_sections:
        raise RuntimeError(
            "Source content or heading metadata changed."
        )

    by_id = {segment["segment_id"]: segment for segment in segments}
    for unit in units:
        sources = [by_id[segment_id] for segment_id in unit["segment_ids"]]
        if not sources or len({get_group_key(source) for source in sources}) != 1:
            raise RuntimeError("Invalid consolidated source group.")
        if create_knowledge_unit(sources) != unit:
            raise RuntimeError("Consolidated unit content or metadata changed.")
        if unit["word_count"] > MAX_UNIT_WORDS:
            raise RuntimeError(
                "Knowledge unit exceeds maximum size."
            )

    return True


def print_summary(segments, units):
    """Print aggregate statistics without private content."""

    counts = Counter()

    for unit in units:

        words = unit["word_count"]

        if words < MIN_UNIT_WORDS:
            counts["short"] += 1

        elif words < 600:
            counts["medium"] += 1

        elif words <= 1000:
            counts["ideal"] += 1

        else:
            counts["large"] += 1

    total_words = sum(
        unit["word_count"]
        for unit in units
    )

    print("\nKnowledge Consolidation Summary")
    print("-" * 40)

    print("Original segments:", len(segments))
    print("Consolidated units:", len(units))

    print("Short units:", counts["short"])
    print("Medium units:", counts["medium"])
    print("Ideal units:", counts["ideal"])
    print("Large units:", counts["large"])

    print("Total consolidated words:", total_words)

    if units:

        print(
            "Average words per unit:",
            round(total_words / len(units), 2),
        )

        print(
            "Largest unit:",
            max(
                unit["word_count"]
                for unit in units
            ),
            "words",
        )

    if segments:

        reduction = (
            1 - len(units) / len(segments)
        ) * 100

        print(
            "Segment count reduction:",
            f"{reduction:.2f}%",
        )

    print("Source segment preservation: PASSED")
    print("Content preservation: PASSED")
    print("Heading preservation: PASSED")
    print("Word count validation: PASSED")
    print("Maximum unit size validation: PASSED")

    print("Private knowledge content was not printed.")

    print(
        "Knowledge consolidation completed successfully."
    )
