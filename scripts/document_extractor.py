
"""
Data by Bibek - AI Publishing Engine
Module: Document Content Extraction
"""

import urllib.request
import urllib.parse

from google_http import read_json


GOOGLE_DOC_TYPE = "application/vnd.google-apps.document"


def extract_google_doc(access_token, document_id):
    """Extract Google Docs content across all tabs."""

    url = (
        "https://docs.googleapis.com/v1/documents/"
        + urllib.parse.quote(document_id, safe="")
        + "?includeTabsContent=true"
    )

    request = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + access_token
        },
    )

    document = read_json(request, timeout=120)

    result = {
        "document_id": document_id,
        "title": document.get("title", ""),
        "tabs": [],
        "statistics": {
            "tabs": 0,
            "paragraphs": 0,
            "headings": 0,
            "tables": 0,
            "inline_objects": 0,
            "inline_only_paragraphs": 0,
            "characters": 0,
            "words": 0,
        },
    }

    stats = result["statistics"]

    def extract_elements(elements):
        blocks = []

        for element in elements:

            if "paragraph" in element:
                paragraph = element["paragraph"]

                text = "".join(
                    item.get("textRun", {}).get("content", "")
                    for item in paragraph.get("elements", [])
                ).strip()

                style = paragraph.get(
                    "paragraphStyle", {}
                ).get("namedStyleType", "")

                inline_objects = sum("inlineObjectElement" in item for item in paragraph.get("elements", []))
                stats["inline_objects"] += inline_objects
                if inline_objects and not text:
                    stats["inline_only_paragraphs"] += 1

                if text:
                    is_heading = (
                        style.startswith("HEADING_")
                        or style == "TITLE"
                    )

                    stats["paragraphs"] += 1
                    stats["characters"] += len(text)
                    stats["words"] += len(text.split())

                    if is_heading:
                        stats["headings"] += 1

                    blocks.append({
                        "type": (
                            "heading" if is_heading
                            else "paragraph"
                        ),
                        "style": style,
                        "text": text,
                    })

            elif "table" in element:
                stats["tables"] += 1
                rows = []

                for row in element["table"].get(
                    "tableRows", []
                ):
                    cells = []

                    for cell in row.get("tableCells", []):
                        cells.append(
                            extract_elements(
                                cell.get("content", [])
                            )
                        )

                    rows.append(cells)

                blocks.append({
                    "type": "table",
                    "rows": rows,
                })

            elif "tableOfContents" in element:
                blocks.append({
                    "type": "table_of_contents",
                    "content": extract_elements(
                        element["tableOfContents"].get(
                            "content", []
                        )
                    ),
                })

        return blocks

    def extract_tab(tab, parent_path=None):
        properties = tab.get("tabProperties", {})
        title = properties.get("title", "Untitled")
        path = (parent_path or []) + [title]

        document_tab = tab.get("documentTab", {})

        stats["tabs"] += 1

        result["tabs"].append({
            "tab_id": properties.get("tabId", ""),
            "title": title,
            "path": path,
            "content": extract_elements(
                document_tab.get("body", {}).get(
                    "content", []
                )
            ),
        })

        for child in tab.get("childTabs", []):
            extract_tab(child, path)

    if document.get("tabs"):
        for tab in document["tabs"]:
            extract_tab(tab)
    else:
        stats["tabs"] = 1

        result["tabs"].append({
            "tab_id": "",
            "title": "Main",
            "path": ["Main"],
            "content": extract_elements(
                document.get("body", {}).get("content", [])
            ),
        })

    return result


def extract_document(access_token, document):
    """Select the appropriate document extraction method."""

    mime_type = document.get("mimeType", "")

    if mime_type == GOOGLE_DOC_TYPE:
        return extract_google_doc(
            access_token,
            document["id"],
        )

    raise NotImplementedError(
        "Extraction is not yet supported for this file type."
    )


def print_summary(result):
    """Print statistics without exposing private content."""

    print("Document extraction successful.")

    for key, value in result["statistics"].items():
        label = key.replace("_", " ").capitalize()
        print(f"{label}: {value}")

    print("Private document content was not printed.")
