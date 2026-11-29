
"""
Data by Bibek - AI Publishing Engine
Module: Google Drive Document Discovery

Discovers accessible documents recursively
without exposing private content in public logs.
"""

import os
import json
import urllib.request
import urllib.parse
from collections import Counter


FOLDER_TYPE = "application/vnd.google-apps.folder"

SUPPORTED_TYPES = {
    "application/vnd.google-apps.document": "Google Docs",
    "application/vnd.google-apps.spreadsheet": "Google Sheets",
    "application/pdf": "PDF",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Word",
    "text/plain": "Text",
    "text/markdown": "Markdown",
}


def discover_documents(access_token, root_folder_id):
    """Discover files recursively inside Google Drive."""

    visited = set()
    pending = [root_folder_id]
    documents = {}

    while pending:
        folder_id = pending.pop()

        if folder_id in visited:
            continue

        visited.add(folder_id)
        page_token = None

        while True:
            params = {
                "q": f"'{folder_id}' in parents and trashed = false",
                "fields": (
                    "nextPageToken,"
                    "files(id,name,mimeType,modifiedTime,parents)"
                ),
                "pageSize": 100,
            }

            if page_token:
                params["pageToken"] = page_token

            url = (
                "https://www.googleapis.com/drive/v3/files?"
                + urllib.parse.urlencode(params)
            )

            request = urllib.request.Request(
                url,
                headers={
                    "Authorization": "Bearer " + access_token
                },
            )

            with urllib.request.urlopen(
                request, timeout=60
            ) as response:
                data = json.load(response)

            for item in data.get("files", []):
                if item["mimeType"] == FOLDER_TYPE:
                    pending.append(item["id"])
                else:
                    documents[item["id"]] = item

            page_token = data.get("nextPageToken")

            if not page_token:
                break

    return {
        "folders_scanned": len(visited),
        "documents": list(documents.values()),
    }


def print_summary(result):
    """Print discovery statistics without private filenames."""

    documents = result["documents"]

    counts = Counter(
        item["mimeType"] for item in documents
    )

    print("Google Drive discovery successful.")
    print("Folders scanned:", result["folders_scanned"])
    print("Total files discovered:", len(documents))

    for mime_type, label in SUPPORTED_TYPES.items():
        print(f"{label}: {counts[mime_type]}")

    unsupported = sum(
        count
        for mime_type, count in counts.items()
        if mime_type not in SUPPORTED_TYPES
    )

    print("Other file types:", unsupported)
    print("Private filenames and content were not printed.")


if __name__ == "__main__":
    access_token = os.environ["ACCESS_TOKEN"]
    root_folder_id = os.environ["DRIVE_FOLDER_ID"]

    result = discover_documents(
        access_token,
        root_folder_id,
    )

    print_summary(result)
