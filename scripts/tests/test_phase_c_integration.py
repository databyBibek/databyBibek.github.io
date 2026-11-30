"""Synthetic handoffs across the independently developed Phase C modules."""

from dataclasses import replace
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from document_intake import contracts as document
from document_intake.engine import DocumentExtractor
from private_library import contracts as registry
from private_library.document_bridge import project_document
from private_library.enrichment_registry import EnrichmentRegistry
from private_library.relationship_contracts import Ref
from private_library.sqlite_registry import LeaseRejected
from test_enrichment import BASE
from test_media_intelligence import TOOLS_PRESENT
from test_private_registry import GRANT


class DocumentHandoffTests(unittest.TestCase):
    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory())
        self.db = self.enterContext(EnrichmentRegistry(
            Path(scratch) / "synthetic.sqlite3",
            scope="synthetic", supported_mime_types={"text/plain"},
        ))
        self.engine = DocumentExtractor()

    def inventory(self, sequence, *records):
        return self.db.reconcile(registry.DiscoverySnapshot("synthetic", sequence, True, records))

    def test_document_to_registry_and_enrichment_after_retry(self):
        inputs = (BASE.encode(), BASE.replace("technician", "operator").encode())
        records = tuple(registry.Observation(registry.SourceIdentity("synthetic", f"fixture-{i}"),
                                             "r1", "text/plain") for i in range(len(inputs)))
        outcomes = self.inventory(1, *records)
        self.assertIsNone(self.db.claim(outcomes[0].source_id))
        refs = []
        for record, payload in zip(outcomes, inputs, strict=True):
            self.db.set_rights(record.source_id, record.revision, GRANT)
            lease = self.db.claim(record.source_id)
            source = document.Source(lease.identity.provider, lease.identity.file_id, lease.revision)
            rendition = self.engine.extract(source, payload, filename="synthetic-private.txt")
            with self.assertRaisesRegex(ValueError, "leased revision"):
                project_document(lease, replace(rendition, source=replace(source, revision="r2")))
            extraction = project_document(lease, rendition)
            self.db.fail(lease, "extract_failed")
            with self.assertRaises(LeaseRejected):
                self.db.complete(lease, extraction)
            retry = self.db.claim(record.source_id, retry_failed=True)
            self.assertEqual(self.db.complete(retry, project_document(retry, rendition)), "completed")
            stored, = self.db.read_units(record.source_id, record.revision)
            self.assertEqual(stored.unit.location, registry.DocumentLines(1, 1))
            self.assertEqual(stored.unit.text.encode(), payload)
            self.assertEqual(stored.classification_status, "unclassified")
            state = self.db.get_revision(record.source_id, record.revision)
            self.assertEqual(state.exact_sha256, sha256(payload).hexdigest())
            self.assertEqual(state.extractor_version, "c4-document-v1+registry-document-v1")
            refs.append(Ref("revision", record.source_id, record.revision))
        decision = self.db.assess_pair(*refs)
        self.assertEqual(decision.disposition, "near_duplicate")
        self.assertEqual(self.db.relationship(decision.relationship_ids[0]).status, "inferred")
        unchanged = self.inventory(2, *records)
        self.assertTrue(all(item.change == "unchanged" and item.status == "completed" for item in unchanged))

    def test_typed_projection_preserves_structure_uncertainty_and_authorization(self):
        outcome, = self.inventory(1, registry.Observation(registry.SourceIdentity("synthetic", "rendition"),
                                                         "r1", "text/plain"))
        self.db.set_rights(outcome.source_id, "r1", GRANT)
        lease = self.db.claim(outcome.source_id)
        source = document.Source("synthetic", "rendition", "r1")
        rendition = document.Document(source, "synthetic", (
            document.Block("heading", document.Section(2, 9), "Fixture heading", level=2),
            document.Block("table", document.Range("Sheet", "A1:B1"), cells=(
                document.Cell("B1", "7", "2+5"),
            )),
            document.Block("text", document.Slide(3, 14), "Synthetic drawing description"),
            document.Block("field", document.Field(("rates", 0)), "125"),
            document.Block("page", document.Page(2), "Synthetic page"),
        ), frozenset({"embedded_media_review"}))
        projected = project_document(lease, rendition)
        self.db.set_rights(outcome.source_id, "r1", registry.Rights())
        with self.assertRaises(LeaseRejected):
            self.db.complete(lease, projected)
        self.db.set_rights(outcome.source_id, "r1", GRANT)
        retry = self.db.claim(outcome.source_id)
        self.db.complete(retry, project_document(retry, rendition))
        units = [item.unit for item in self.db.read_units(outcome.source_id, "r1")]
        self.assertEqual(units[0].key, "1:heading:level-2")
        self.assertEqual(units[0].location, registry.DocumentSection(2, 9))
        self.assertEqual(json.loads(units[1].text)["cells"][0], {"address": "B1", "value": "7", "formula": "2+5"})
        self.assertEqual(units[2].location, registry.Slide(3, 14))
        self.assertEqual(units[3].location, registry.StructuredField(("rates", 0)))
        self.assertEqual(units[4].location, registry.Page(2))
        self.assertTrue(all(unit.quality == "uncertain" for unit in units))


@unittest.skipUnless(TOOLS_PRESENT and find_spec("PIL"), "Optional media and visual dependencies required")
class FrameHandoffTests(unittest.TestCase):
    def test_media_frame_requires_separate_visual_authorization(self):
        from media_intelligence.contracts import RepresentativeFrame, SourceRevision
        from media_intelligence.ffmpeg_backend import Limits, open_media
        from visual_intelligence.contracts import VisualKind, VisualRights, VisualSource
        from visual_intelligence.images import analyze_image

        scratch = Path(self.enterContext(TemporaryDirectory()))
        fixture = scratch / "synthetic.mp4"
        subprocess.run(
            [shutil.which("ffmpeg", path=os.defpath), "-v", "error", "-nostdin", "-f", "lavfi",
             "-i", "testsrc2=size=96x64:rate=12:duration=1", "-c:v", "mpeg4", "-threads", "1", str(fixture)],
            check=True, capture_output=True, timeout=10,
        )
        source = SourceRevision("synthetic-private-media", "r1")
        with open_media(fixture.read_bytes(), source, scratch=scratch, limits=Limits(frames=1)) as session:
            frame, = [item.artifact for item in session.process() if isinstance(item.artifact, RepresentativeFrame)]
        self.assertEqual(list(scratch.iterdir()), [fixture])
        image_source = VisualSource("synthetic", frame.source.source_id, frame.source.revision)
        with self.assertRaises(PermissionError):
            analyze_image(frame.png, source=image_source, rights=VisualRights())
        result = analyze_image(frame.png, source=image_source, rights=VisualRights(True, True),
                               kind=VisualKind.SCREENSHOT)
        self.assertEqual(result.source.revision, source.revision)
        self.assertEqual(result.exact_sha256, sha256(frame.png).hexdigest())
        self.assertEqual(result.metadata.format, "PNG")
        self.assertTrue(0 < frame.seek_anchor_ms < 1000)
        self.assertTrue(result.advanced_visual_review_required)
