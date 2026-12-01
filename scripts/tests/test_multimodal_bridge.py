from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from media_intelligence.contracts import MediaInfo, SourceRevision, Stream, TimeSpan, TranscriptSegment
from private_library.contracts import DiscoverySnapshot, ImageRegion, Observation, Rights, SourceIdentity, TimeRange
from private_library.multimodal_bridge import project_image, project_transcript
from private_library.sqlite_registry import SQLiteRegistry
from visual_intelligence.contracts import (
    ImageMetadata, OCRResult, OCRWord, Region, VisualAnalysis, VisualKind, VisualSource,
)


class MultimodalTests(unittest.TestCase):
    def test_image_and_video_preserve_locators_and_abstention_through_reopen(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "registry.db"
        mime = {"image/png", "video/mp4"}
        image = SourceIdentity("synthetic", "image")
        video = SourceIdentity("synthetic", "video")
        with SQLiteRegistry(path, scope="fixture", supported_mime_types=mime) as registry:
            image_row, video_row = registry.reconcile(DiscoverySnapshot("fixture", 1, True, (
                Observation(image, "1", "image/png"),
                Observation(video, "1", "video/mp4"),
            )))
            for row in (image_row, video_row):
                registry.set_rights(row.source_id, "1", Rights("owned", "internal", True, "denied"))
            lease = registry.claim(image_row.source_id)
            analysis = VisualAnalysis(
                VisualSource(image.provider, image.file_id, "1"), VisualKind.SCREENSHOT,
                ImageMetadata("PNG", 150, 80, "RGB", 64, False, None),
                "a" * 64, 0, (), OCRResult("detected", (
                    OCRWord("capacity", Region(40, 5, 30, 10), 90, (1, 1, 1)),
                    OCRWord("Queue", Region(5, 4, 30, 11), 71, (1, 1, 1)),
                )), (), False, "fixture-v1",
            )
            with self.assertRaisesRegex(ValueError, "image_lease_mismatch"):
                project_image(lease, replace(analysis, source=VisualSource(image.provider, image.file_id, "2")))
            registry.complete(lease, project_image(lease, analysis))
            lease = registry.claim(video_row.source_id)
            source = SourceRevision(video_row.source_id, "1")
            media = MediaInfo(source, "mp4", 2500, (Stream(0, "video", "h264"), Stream(1, "audio", "aac")), "b" * 64)
            segment = TranscriptSegment(source, 1, TimeSpan(300, 890), "Queue capacity depends on load.", .94)
            with self.assertRaisesRegex(ValueError, "invalid_transcript"):
                project_transcript(lease, media, (replace(segment, stream_index=0),))
            registry.complete(lease, project_transcript(lease, media, (segment,)))
        with SQLiteRegistry(path, scope="fixture", supported_mime_types=mime) as registry:
            ocr, = registry.read_units(image_row.source_id, "1")
            transcript, = registry.read_units(video_row.source_id, "1")
            self.assertEqual((ocr.unit.text, ocr.unit.location), ("Queue capacity", ImageRegion(5, 4, 65, 11)))
            self.assertEqual(transcript.unit.location, TimeRange(300, 890))
            for item in (ocr, transcript):
                self.assertEqual(item.unit.quality, "uncertain")
                self.assertEqual(item.classification_status, "unclassified")

    def test_local_mixed_intake_retries_and_reports_aggregate_only(self):
        from private_pilot.multimodal_demo import run_multimodal_demo

        path = Path(self.enterContext(TemporaryDirectory())) / "registry.db"
        result = run_multimodal_demo(path)
        first, waiting, last, changed, authorized = result["runs"]
        self.assertEqual((first["completed"], first["transient_failure"], first["held"]), (9, 1, 1))
        self.assertEqual((waiting["completed"], waiting["retry_deferred"]), (0, 1))
        self.assertEqual((last["completed"], last["already_complete"]), (1, 9))
        summary = result["classification"]
        self.assertEqual(summary["held_evidence"], 2)
        self.assertEqual(sum(summary.values()), 13)
        self.assertEqual(result["dimensions_in_fixture"], 8)
        self.assertTrue(result["duplicate_verified"])
        self.assertTrue(result["conflict_candidate"])
        self.assertEqual((changed["held"], authorized["completed"]), (2, 1))
        self.assertNotIn("synthetic-recording", repr(result))

    def test_review_candidate_preserves_conflict_history_and_rejects_stale_change(self):
        from private_library.relationship_contracts import Evidence
        from private_operations.intake import SyntheticOperationsRegistry
        from private_pilot.multimodal_demo import run_multimodal_demo

        path = Path(self.enterContext(TemporaryDirectory())) / "registry.db"
        result = run_multimodal_demo(path)
        with SyntheticOperationsRegistry(path, supported_mime_types={"text/plain"}, clock=lambda: 10) as registry:
            links = [registry.relationship(identifier) for identifier in result["relationship_ids"]]
            conflict, = (link for link in links if link.kind == "conflicting_information")
            proof = Evidence("owner_fixture_review", (conflict.left, conflict.right))
            registry.review_relationship(conflict.id, "verified", proof, expected_review_count=1)
            with self.assertRaisesRegex(ValueError, "Stale relationship review"):
                registry.review_relationship(conflict.id, "rejected", proof, expected_review_count=1)
            self.assertEqual([item.status for item in registry.relationship(conflict.id).reviews],
                             ["inferred", "verified"])

    def test_taxonomy_owner_review_is_versioned_and_source_bound(self):
        from editorial_dashboard import storage
        from private_library.contracts import Rights
        from private_library.taxonomy_proposals import read_taxonomy_proposal, review_taxonomy_proposal
        from private_operations.intake import SyntheticOperationsRegistry
        from private_pilot.multimodal_demo import run_multimodal_demo
        from unittest.mock import patch

        root = Path(self.enterContext(TemporaryDirectory()))
        path = root / "registry.db"
        editor = root / "studio.db"
        with patch.multiple(storage, ROOT=root, DATABASE=editor):
            storage.initialize()
            result = run_multimodal_demo(path, editor_database=editor)
        with SyntheticOperationsRegistry(path, supported_mime_types={"text/plain"}, clock=lambda: 10) as registry:
            identifier = result["taxonomy_proposal_id"]
            self.assertEqual(read_taxonomy_proposal(registry, identifier)["outcome"], "proposed")
            review_taxonomy_proposal(registry, identifier, "verified", expected_count=1)
            self.assertEqual(read_taxonomy_proposal(registry, identifier)["count"], 2)
            with self.assertRaisesRegex(ValueError, "stale_taxonomy_review"):
                review_taxonomy_proposal(registry, identifier, "rejected", expected_count=1)
            source = registry._db.execute("SELECT id FROM sources WHERE file_id = 'synthetic-network'").fetchone()[0]
            registry.set_rights(source, "2", Rights())
            with self.assertRaises(PermissionError):
                read_taxonomy_proposal(registry, identifier)

    def test_semantic_relationship_suggestion_cannot_override_conflicting_details(self):
        from private_library.duplicate_intelligence import LocalEmbeddingSimilarity

        class FixtureEmbeddings:
            def embed(self, texts, *, role):
                self.calls += 1
                return ((1, 0), (1, 0))

            calls = 0

        local = FixtureEmbeddings()
        matcher = LocalEmbeddingSimilarity(local, "controlled-fixture")
        first = "Review the stored packet forwarding decisions before changing routing policy inside the test lab."
        second = "Inspect the current network path evidence before changing how traffic reaches its intended destination."
        self.assertEqual(matcher.assess(first, second).disposition, "semantic_related_candidate")
        self.assertEqual(matcher.assess(first + " Set timeout to 30 seconds.",
                                        first + " Set timeout to 60 seconds.").kind, "conflicting_information")
        self.assertEqual(local.calls, 1)

    def test_native_ocr_diagram_labels_reach_registry_as_uncertain_evidence(self):
        from io import BytesIO
        import shutil
        import subprocess

        from PIL import Image, ImageDraw, ImageFont
        from visual_intelligence.contracts import VisualRights
        from visual_intelligence.images import analyze_image
        from visual_intelligence.ocr import TesseractOCR

        if not shutil.which("tesseract") or "eng" not in subprocess.check_output(
            ["tesseract", "--list-langs"], text=True, timeout=5
        ).splitlines():
            self.skipTest("Local English OCR unavailable")
        data = BytesIO()
        with Image.new("RGB", (720, 220), "white") as canvas:
            draw = ImageDraw.Draw(canvas)
            draw.text((30, 28), "Synthetic intake diagram", fill="black", font=ImageFont.load_default(size=36))
            draw.text((30, 112), "Queue worker", fill="black", font=ImageFont.load_default(size=36))
            canvas.save(data, format="PNG")
        root = Path(self.enterContext(TemporaryDirectory()))
        identity = SourceIdentity("synthetic", "diagram")
        with SQLiteRegistry(root / "registry.db", scope="fixture", supported_mime_types={"image/png"}) as registry:
            found, = registry.reconcile(DiscoverySnapshot("fixture", 1, True, (Observation(
                identity, "1", "image/png",
            ),)))
            registry.set_rights(found.source_id, "1", Rights("owned", "internal", True, "denied"))
            lease = registry.claim(found.source_id)
            result = analyze_image(
                data.getvalue(), source=VisualSource("synthetic", "diagram", "1"),
                rights=VisualRights(True, True), kind=VisualKind.NETWORK_DIAGRAM, ocr=TesseractOCR(),
            )
            registry.complete(lease, project_image(lease, result))
            units = registry.read_units(found.source_id, "1")
            self.assertIn("Queue worker", " ".join(entry.unit.text for entry in units))
            self.assertTrue(all(entry.unit.quality == "uncertain" and isinstance(entry.unit.location, ImageRegion)
                                for entry in units))
