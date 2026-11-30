
"""
Data by Bibek - AI Publishing Engine
Module: Knowledge Processing Pipeline
"""

import os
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
    segment_knowledge,
    print_summary as print_segmentation_summary,
)
from knowledge_consolidator import (
    consolidate_knowledge,
    print_summary as print_consolidation_summary,
)

def run_pipeline(access_token, root_folder_id):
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

        segments = segment_knowledge(extracted_documents)

    if not segments:
        raise RuntimeError("No knowledge segments generated.")

    print_segmentation_summary(segments)

    units = consolidate_knowledge(segments)

    if not units:
        raise RuntimeError("No consolidated knowledge units generated.")

    print_consolidation_summary(segments, units)

    print("Knowledge pipeline completed successfully.")

    return units


if __name__ == "__main__":

    access_token = os.environ["ACCESS_TOKEN"]
    root_folder_id = os.environ["DRIVE_FOLDER_ID"]

    run_pipeline(
        access_token,
        root_folder_id,
    )
