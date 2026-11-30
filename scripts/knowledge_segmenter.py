
"""
Data by Bibek - AI Publishing Engine
Module: Intelligent Knowledge Segmentation
"""

import hashlib
import json
from collections import Counter


MAX_SEGMENT_WORDS = 1200


def generate_hash(value):
    """Generate a deterministic content fingerprint."""

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def block_to_text(block):
    """Convert structured content blocks into readable text."""

    block_type = block.get("type", "")

    if block_type in ("heading", "paragraph"):
        return block.get("text", "")

    if block_type == "table":
        rows = []

        for row in block.get("rows", []):
            cells = []

            for cell in row:
                cell_text = " ".join(
                    block_to_text(item)
                    for item in cell
                )
                cells.append(cell_text)

            rows.append(" | ".join(cells))

        return "\n".join(rows)

    if block_type == "table_of_contents":
        return ""

    return ""


def audit_word_counts(documents, segments):
    """Reconcile extractor words with what the segmenter actually emits."""
    counts = Counter()

    def count_block(block, in_table=False, in_contents=False):
        block_type = block["type"]
        if block_type == "table_of_contents":
            for child in block["content"]:
                count_block(child, in_table, in_contents=True)
        elif block_type == "table":
            if not in_contents:
                counts["table separators"] += sum(max(0, len(row) - 1) for row in block["rows"])
            for row in block["rows"]:
                for cell in row:
                    for child in cell:
                        count_block(child, in_table=True, in_contents=in_contents)
        elif block_type in ("heading", "paragraph"):
            words = len(block["text"].split())
            counts["extracted"] += words
            if in_contents:
                counts["table of contents omitted"] += words
            elif not in_table and block_type == "heading":
                counts["heading metadata only"] += words

    for document in documents:
        for tab in document["tabs"]:
            for block in tab["content"]:
                count_block(block)

    extracted = sum(document["statistics"]["words"] for document in documents)
    counts["segmented"] = sum(segment["word_count"] for segment in segments)
    expected = (
        counts["extracted"] - counts["table of contents omitted"]
        - counts["heading metadata only"] + counts["table separators"]
    )
    if counts["extracted"] != extracted or counts["segmented"] != expected:
        raise RuntimeError("Extraction and segmentation word counts did not reconcile.")
    return counts


def heading_level(style):
    """Determine the hierarchy level of a heading."""

    if style == "TITLE":
        return 0

    if style.startswith("HEADING_"):
        try:
            return int(style.split("_")[-1])
        except ValueError:
            pass

    return 1


def segment_document(document, *, topic_paths=None):
    """Divide a document into structured knowledge segments."""

    segments = []

    document_id = document["document_id"]

    for tab_index, tab in enumerate(document.get("tabs", [])):

        heading_stack = []
        buffer = []
        word_count = 0
        section_number = 0

        def flush_segment():
            nonlocal buffer, word_count, section_number

            content = "\n\n".join(buffer).strip()

            if not content:
                buffer = []
                word_count = 0
                return

            section_number += 1

            headings = [
                item["text"]
                for item in heading_stack
            ]

            fingerprint = generate_hash(content)

            identity = json.dumps(
                [
                    document_id,
                    tab.get("tab_id", ""),
                    headings,
                    section_number,
                ],
                ensure_ascii=False,
            )

            segment_id = generate_hash(identity)[:24]
            if topic_paths is not None:
                # Text labels are not occurrence identities. Use source positions.
                topic_paths[segment_id] = (
                    document_id, tab_index, tuple(item["block_index"] for item in heading_stack)
                )

            segments.append({
                "segment_id": segment_id,
                "source_document_id": document_id,
                "source_document_title": document.get("title", ""),
                "tab_id": tab.get("tab_id", ""),
                "tab_path": tab.get("path", []),
                "heading_path": headings,
                "section_number": section_number,
                "content": content,
                "word_count": len(content.split()),
                "content_hash": fingerprint,
            })

            buffer = []
            word_count = 0

        for block_index, block in enumerate(tab.get("content", [])):

            if block.get("type") == "heading":

                flush_segment()

                level = heading_level(
                    block.get("style", "")
                )

                while (
                    heading_stack
                    and heading_stack[-1]["level"] >= level
                ):
                    heading_stack.pop()

                heading_stack.append({
                    "level": level,
                    "block_index": block_index,
                    "text": block.get("text", ""),
                })

                continue

            text = block_to_text(block).strip()

            if not text:
                continue

            words = text.split()

            if (
                buffer
                and word_count + len(words) > MAX_SEGMENT_WORDS
            ):
                flush_segment()

            if len(words) > MAX_SEGMENT_WORDS:

                for start in range(
                    0, len(words), MAX_SEGMENT_WORDS
                ):
                    chunk = words[
                        start:start + MAX_SEGMENT_WORDS
                    ]

                    buffer.append(" ".join(chunk))
                    word_count = len(chunk)

                    flush_segment()

            else:
                buffer.append(text)
                word_count += len(words)

        flush_segment()

    return segments


def segment_knowledge(documents, *, topic_paths=None):
    """Segment all extracted knowledge documents."""

    segments = []

    for document in documents:
        segments.extend(
            segment_document(document, topic_paths=topic_paths)
        )

    return segments


def print_summary(segments):
    """Report segmentation statistics without private content."""

    counts = Counter()

    for segment in segments:

        words = segment["word_count"]

        if words < 100:
            counts["short"] += 1
        elif words < 500:
            counts["medium"] += 1
        else:
            counts["long"] += 1

    total_words = sum(
        segment["word_count"]
        for segment in segments
    )

    print("\nKnowledge Segmentation Summary")
    print("-" * 40)

    print("Total segments:", len(segments))
    print("Short segments:", counts["short"])
    print("Medium segments:", counts["medium"])
    print("Long segments:", counts["long"])
    print("Total segmented words:", total_words)

    if segments:
        print(
            "Average words per segment:",
            round(total_words / len(segments), 2)
        )

        print(
            "Largest segment:",
            max(s["word_count"] for s in segments),
            "words"
        )

    print("Private segment content was not printed.")
    print("Knowledge segmentation completed successfully.")
