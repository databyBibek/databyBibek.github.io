
"""
Data by Bibek - AI Publishing Engine
Module: Knowledge Processing Pipeline
"""

import argparse
import os
import sys
from collections import Counter

from drive_discovery import (
    discover_documents,
    print_summary as print_discovery_summary,
)

from document_extractor import (
    extract_document,
    GOOGLE_DOC_TYPE,
)
from knowledge_segmenter import (
    audit_word_counts,
    segment_knowledge,
    print_summary as print_segmentation_summary,
)
from knowledge_consolidator import (
    consolidate_knowledge,
    print_summary as print_consolidation_summary,
)

def run_pipeline(access_token, root_folder_id, *, classifier=None):
    """Discover and extract knowledge from supported documents."""

    print("Starting Data by Bibek Knowledge Pipeline.")

    discovery = discover_documents(
        access_token,
        root_folder_id,
    )

    print_discovery_summary(discovery)

    documents = discovery["documents"]

    extracted_documents = []
    totals = Counter()

    skipped = 0
    failed = 0

    for document in documents:

        if document["mimeType"] != GOOGLE_DOC_TYPE:
            skipped += 1
            continue

        try:
            result = extract_document(
                access_token,
                document,
            )

            if result["statistics"]["words"] == 0:
                raise ValueError("Empty document content.")

            extracted_documents.append(result)
            totals.update(result["statistics"])

            print(
                f"Document {len(extracted_documents)} "
                "extracted successfully."
            )

        except Exception as error:
            failed += 1

            print(
                "Document extraction failed:",
                type(error).__name__,
            )

    print("\nKnowledge Pipeline Summary")
    print("-" * 40)

    print("Folders scanned:", discovery["folders_scanned"])
    print("Files discovered:", len(documents))
    print("Documents extracted:", len(extracted_documents))
    print("Unsupported files skipped:", skipped)
    print("Failed extractions:", failed)

    print("\nExtracted Knowledge Statistics")

    for key in (
        "tabs",
        "paragraphs",
        "headings",
        "tables",
        "inline_objects",
        "characters",
        "words",
    ):
        label = key.replace("_", " ").capitalize()
        print(f"{label}: {totals[key]}")

    print("\nPrivate source content was not printed.")

    if failed:
        raise RuntimeError("One or more extractions failed.")

    if not extracted_documents:
        raise RuntimeError("No documents were extracted.")

    topic_paths = {} if classifier is not None else None
    segments = segment_knowledge(extracted_documents, topic_paths=topic_paths)

    if not segments:
        raise RuntimeError("No knowledge segments generated.")

    print_segmentation_summary(segments)

    word_counts = audit_word_counts(extracted_documents, segments)
    print("\nExtraction to segmentation word count audit")
    for label in ("extracted", "heading metadata only", "table of contents omitted", "table separators", "segmented"):
        print(f"{label.capitalize()}: {word_counts[label]}")

    units = consolidate_knowledge(segments)

    if not units:
        raise RuntimeError("No consolidated knowledge units generated.")

    print_consolidation_summary(segments, units)

    if classifier is not None:
        from knowledge_classifier import print_summary as print_classification_summary

        from context_diagnostics import print_context_diagnostics
        from knowledge_topics import compare_topic_classification, print_topic_comparison

        baseline = [classifier.classify(unit) for unit in units]
        print_classification_summary(baseline)
        print_context_diagnostics(classifier, extracted_documents, segments, units, topic_paths, baseline)
        topic_results, topic_counts = compare_topic_classification(classifier, units, topic_paths, baseline)
        print_topic_comparison(baseline, topic_results, topic_counts)

    print("Knowledge pipeline completed successfully.")

    return units


def main():
    parser = argparse.ArgumentParser(description="Process private Google Docs in memory.")
    parser.add_argument("--classify", action="store_true", help="Report aggregate classification counts.")
    args = parser.parse_args()
    try:
        classifier = None
        if args.classify:
            from knowledge_classifier import KnowledgeClassifier, load_taxonomy

            classifier = KnowledgeClassifier(load_taxonomy())
        run_pipeline(os.environ["ACCESS_TOKEN"], os.environ["DRIVE_FOLDER_ID"], classifier=classifier)
    except Exception as error:
        # API and parsing exceptions can carry private identifiers or source text.
        print(f"Knowledge pipeline failed ({type(error).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
