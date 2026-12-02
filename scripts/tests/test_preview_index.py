from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from editorial_dashboard import review, storage
from editorial_dashboard.preview_index import (
    IndexAction, IndexMetadata, _write_discovery_fixture, index_digest, preview_master_index,
    rehearse_discovery_export, synchronize_index,
)
from editorial_dashboard.publication import OwnerAction, ReleaseRejected, stage_owner_release
from release_validation.gate import Claim, Evidence, ReleaseCandidate, digest_candidate


class PreviewIndexTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.multiple(storage, ROOT=self.path, DATABASE=self.path / "editorial.sqlite3"))
        storage.initialize()
        review.initialize_review()
        self.draft = storage.create_draft("Queue basics", "A queue holds pending jobs.")
        self.metadata = IndexMetadata("D06", ("D06-it-automation",), ("queue",),
                                      seo_title="Queue basics", seo_description="A short queue introduction.")

    @staticmethod
    def owner(token):
        return "fixture-owner" if token == "fixture" else None

    def stage(self, previous=None, restores=None):
        current = storage.get_draft(self.draft["id"])
        revision, body = current["revision"], current["content"]
        review.transition(self.draft["id"], revision, "submit")
        review.transition(self.draft["id"], revision, "approve")
        candidate = ReleaseCandidate("synthetic", current["title"], body, "/blog/queues/",
                                     (Claim(body, ("approved",)),),
                                     (Evidence("approved", body, "https://example.org/queues", True, True),))
        action = OwnerAction(self.draft["id"], revision, digest_candidate(candidate), previous, "fixture", True, restores)
        return stage_owner_release(action, candidate, synchronize_preview=True, authenticate_owner=self.owner)

    def sync(self, snapshot, generation, metadata=None):
        metadata = metadata or self.metadata
        return synchronize_index(IndexAction(snapshot.canonical_path, snapshot.revision_id, generation,
                                             index_digest(metadata), "fixture", True),
                                 metadata, authenticate_owner=self.owner)

    def test_create_correct_archive_and_rollback_keep_identity_and_sync(self):
        first = self.stage()
        self.assertEqual((self.sync(first, 0), self.sync(first, 0)), (1, 1))
        initial, = preview_master_index()
        self.assertEqual(rehearse_discovery_export(), {"discoverable": 1, "archived": 0})
        storage.save_draft("Queue basics revised", "A queue can limit pending jobs.", 1, self.draft["id"])
        second = self.stage(previous=first.revision_id)
        with self.assertRaisesRegex(ReleaseRejected, "out_of_sync"):
            preview_master_index()
        with self.assertRaisesRegex(ReleaseRejected, "stale_index_release"):
            self.sync(first, 1)
        self.assertEqual(self.sync(second, 1), 2)
        self.assertEqual(self.sync(second, 2, replace(self.metadata, archived=True)), 3)
        self.assertEqual(rehearse_discovery_export(), {"discoverable": 0, "archived": 1})
        storage.save_draft("Queue basics", first.body, 2, self.draft["id"])
        restored = self.stage(previous=second.revision_id, restores=first.revision_id)
        self.assertEqual(self.sync(restored, 3), 4)
        entry, = preview_master_index()
        self.assertEqual((entry["article_id"], entry["canonical_path"]), (initial["article_id"], initial["canonical_path"]))
        self.assertEqual(entry["revision"], 3)

    def test_withdrawn_review_and_interrupted_export_fail_closed(self):
        first = self.stage()
        review.transition(self.draft["id"], 1, "return")
        with self.assertRaisesRegex(ReleaseRejected, "editorial_review_required"):
            self.sync(first, 0)
        file = _write_discovery_fixture(self.path, ())
        original = file.read_bytes()
        def interrupt():
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            _write_discovery_fixture(self.path, ({"status": "preview"},), before_commit=interrupt)
        self.assertEqual(file.read_bytes(), original)
        self.assertFalse(any(path.name.startswith("tmp") for path in self.path.iterdir()))

    def test_metadata_blocks_foreign_category_and_sensitive_seo(self):
        with self.assertRaisesRegex(ValueError, "invalid_index_categories"):
            index_digest(replace(self.metadata, dimension="D01"))
        with self.assertRaisesRegex(ValueError, "invalid_index_seo"):
            index_digest(replace(self.metadata, seo_title="Contact alice@example.org"))

    def test_native_noindex_website_build_fences_drift_and_archival(self):
        import os
        from editorial_dashboard.website_rehearsal import _build, rehearse_website

        if os.environ.get("DBB_JEKYLL_REHEARSAL") != "1":
            self.skipTest("Explicit local Bundler/Jekyll acceptance required")
        first = self.stage()
        metadata = replace(self.metadata, seo_title="Queue lesson")
        self.assertEqual(self.sync(first, 0, metadata), 1)
        self.assertEqual(rehearse_website()["routes_verified"], 1)

        def change_rendered_body(root, output, config):
            _build(root, output, config)
            path = next(output.rglob("index.html"))
            text = path.read_text(encoding="utf-8").replace("<article>", "<article><p>Unexpected text.</p>")
            path.write_text(text, encoding="utf-8")

        with self.assertRaisesRegex(ReleaseRejected, "website_rehearsal_body_mismatch"):
            rehearse_website(build=change_rendered_body)

        def hide_rendered_body(root, output, config):
            _build(root, output, config)
            path = next(output.rglob("index.html"))
            text = path.read_text(encoding="utf-8").replace("<article>", "<article hidden>")
            path.write_text(text, encoding="utf-8")

        with self.assertRaisesRegex(ReleaseRejected, "website_rehearsal_body_mismatch"):
            rehearse_website(build=hide_rendered_body)

        def corrupt_manifest(root, output, config):
            _build(root, output, config)
            (output / "master-index.json").write_text("{", encoding="utf-8")

        with self.assertRaisesRegex(ReleaseRejected, "invalid_website_rehearsal_manifest"):
            rehearse_website(build=corrupt_manifest)
        self.assertEqual(rehearse_website()["routes_verified"], 1)

        def unexpected_output(root, output, config):
            _build(root, output, config)
            (output / "extra.html").write_text("Synthetic unpublished content.", encoding="utf-8")

        with self.assertRaisesRegex(ReleaseRejected, "unexpected_website_rehearsal_output"):
            rehearse_website(build=unexpected_output)
        self.assertEqual(rehearse_website()["routes_verified"], 1)

        def archive_during_build(*args):
            _build(*args)
            self.sync(first, 1, replace(metadata, archived=True))

        with self.assertRaisesRegex(ReleaseRejected, "website_rehearsal_index_drift"):
            rehearse_website(build=archive_during_build)
        result = rehearse_website()
        self.assertEqual((result["routes_verified"], result["archived"]), (0, 1))
