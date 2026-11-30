from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from document_extractor import extract_google_doc, GOOGLE_DOC_TYPE
from drive_discovery import discover_documents, FOLDER_TYPE
from google_http import read_json
from knowledge_classifier import KnowledgeClassifier, load_taxonomy
from knowledge_consolidator import consolidate_knowledge, validate_consolidation
from knowledge_pipeline import main, run_pipeline
from knowledge_segmenter import audit_word_counts, segment_knowledge


def paragraph(text, style="NORMAL_TEXT", inline_object=False):
    elements = [{"textRun": {"content": text}}]
    if inline_object:
        elements.append({"inlineObjectElement": {"inlineObjectId": "synthetic-image"}})
    return {"paragraph": {"elements": elements, "paragraphStyle": {"namedStyleType": style}}}


def tab(tab_id, blocks, children=()):
    return {
        "tabProperties": {"tabId": tab_id, "title": tab_id},
        "documentTab": {"body": {"content": blocks}},
        "childTabs": children,
    }


def synthetic_document():
    table = {"table": {"tableRows": [{"tableCells": [
        {"content": [paragraph("cell heading", "HEADING_2")]},
        {"content": [paragraph("second cell")]},
    ]}]}}
    contents = {"tableOfContents": {"content": [paragraph("omitted navigation")]}}
    blocks = [
        paragraph("Xerox Workplace Cloud", "TITLE"),
        paragraph("Print queues", "HEADING_1"),
        paragraph("A synthetic topic.", inline_object=True),
        contents,
        paragraph("Deployment", "HEADING_1"),
        table,
    ]
    child = tab("Child tab", [paragraph("word " * 1201)])
    fixture = {"title": "Synthetic document", "tabs": [tab("Main tab", blocks, (child,))]}
    with patch("document_extractor.read_json", return_value=fixture) as request:
        result = extract_google_doc("synthetic-token", "document/id")
    url = request.call_args.args[0].full_url
    assert url.endswith("/document%2Fid?includeTabsContent=true")
    return result


class DiscoveryTests(unittest.TestCase):
    def test_pagination_nested_folders_and_file_deduplication(self):
        doc = {"id": "doc", "mimeType": GOOGLE_DOC_TYPE}
        folder = {"id": "child", "mimeType": FOLDER_TYPE}
        pages = {
            ("root", None): {"nextPageToken": "second", "files": [folder, doc]},
            ("root", "second"): {"files": [doc, {"id": "pdf", "mimeType": "application/pdf"}]},
            ("child", None): {"files": [doc, {"id": "root", "mimeType": FOLDER_TYPE}]},
        }

        def fetch(request, timeout):
            query = parse_qs(urlsplit(request.full_url).query)
            return pages[query["q"][0].split("'")[1], query.get("pageToken", [None])[0]]

        with patch("drive_discovery.read_json", side_effect=fetch) as mocked:
            result = discover_documents("synthetic-token", "root")
        self.assertEqual(result["folders_scanned"], 2)
        self.assertEqual({item["id"] for item in result["documents"]}, {"doc", "pdf"})
        self.assertEqual(mocked.call_count, 3)

    def test_transient_request_is_retried_but_forbidden_fails_immediately(self):
        transient = HTTPError("https://example.test/", 429, "rate limit", {"Retry-After": "99"}, None)
        with patch("google_http.urlopen", side_effect=[transient, StringIO('{"ok": true}')]), patch(
            "google_http.time.sleep"
        ) as sleep:
            self.assertEqual(read_json("https://example.test/", 1), {"ok": True})
        sleep.assert_called_once_with(30)

        forbidden = HTTPError("https://example.test/", 403, "forbidden", {}, None)
        with patch("google_http.urlopen", side_effect=forbidden) as request:
            with self.assertRaises(HTTPError):
                read_json("https://example.test/", 1)
        request.assert_called_once()


class ProcessingTests(unittest.TestCase):
    def test_extraction_nested_tabs_tables_and_legacy_body(self):
        document = synthetic_document()
        stats = document["statistics"]
        self.assertEqual([item["path"] for item in document["tabs"]],
                         [["Main tab"], ["Main tab", "Child tab"]])
        self.assertEqual((stats["tabs"], stats["tables"], stats["inline_objects"], stats["headings"]),
                         (2, 1, 1, 4))

        fixture = {"body": {"content": [paragraph("legacy document")]}}
        with patch("document_extractor.read_json", return_value=fixture):
            legacy = extract_google_doc("synthetic-token", "legacy")
        self.assertEqual(legacy["tabs"][0]["path"], ["Main"])
        self.assertEqual(legacy["statistics"]["words"], 2)

    def test_segmentation_word_accounting_and_consolidation_integrity(self):
        document = synthetic_document()
        segments = segment_knowledge([document])
        self.assertEqual([segment["word_count"] for segment in segments], [3, 5, 1200, 1])
        counts = audit_word_counts([document], segments)
        self.assertEqual(counts["heading metadata only"], 6)
        self.assertEqual(counts["table of contents omitted"], 2)
        self.assertEqual(counts["table separators"], 1)
        self.assertEqual(counts["extracted"], 1216)
        self.assertEqual(counts["segmented"], 1209)

        units = consolidate_knowledge(segments)
        self.assertEqual([unit["word_count"] for unit in units], [8, 1200, 1])
        self.assertEqual(units[0]["segment_count"], 2)
        self.assertEqual([unit["tab_id"] for unit in units], ["Main tab", "Child tab", "Child tab"])
        self.assertTrue(validate_consolidation(segments, units))

        for field, bad_value in (("content", "six words with a different meaning here"),
                                 ("content_hash", "incorrect"), ("segment_count", 3)):
            with self.subTest(field=field):
                changed = deepcopy(units)
                changed[0][field] = bad_value
                with self.assertRaises(RuntimeError):
                    validate_consolidation(segments, changed)

        wrong_count = deepcopy(segments)
        wrong_count[0]["word_count"] += 1
        with self.assertRaisesRegex(RuntimeError, "did not reconcile"):
            audit_word_counts([document], wrong_count)

    def test_shadow_pipeline_keeps_source_and_classifications_out_of_stdout(self):
        document = synthetic_document()
        output = StringIO()
        discovery = {"folders_scanned": 1, "documents": [
            {"mimeType": GOOGLE_DOC_TYPE}, {"mimeType": "application/pdf"},
        ]}
        with patch("knowledge_pipeline.discover_documents", return_value=discovery), patch(
            "knowledge_pipeline.extract_document", return_value=document
        ), redirect_stdout(output):
            original = run_pipeline("token", "root")
            self.assertNotIn("Knowledge Classification Shadow Summary", output.getvalue())
            classified = run_pipeline("token", "root", classifier=KnowledgeClassifier(load_taxonomy()))
        self.assertEqual(original, classified)
        self.assertIn("Knowledge Classification Shadow Summary", output.getvalue())
        self.assertIn("Context availability by stage (counts only)", output.getvalue())
        self.assertIn("Topic-aware comparison on the same units", output.getvalue())
        self.assertIn("Units evaluated: 3", output.getvalue())
        self.assertIn("Unsupported files skipped: 1", output.getvalue())
        for private_value in ("Synthetic document", "Main tab", "Xerox Workplace Cloud", "document/id"):
            self.assertNotIn(private_value, output.getvalue())

    def test_cli_failure_reports_only_error_type(self):
        with patch("knowledge_pipeline.run_pipeline", side_effect=RuntimeError("synthetic-private")), patch(
            "sys.argv", ["knowledge_pipeline.py"]
        ), patch.dict(os.environ, ACCESS_TOKEN="token", DRIVE_FOLDER_ID="root"), redirect_stderr(StringIO()) as stderr:
            self.assertEqual(main(), 1)
        self.assertEqual(stderr.getvalue(), "Knowledge pipeline failed (RuntimeError).\n")
