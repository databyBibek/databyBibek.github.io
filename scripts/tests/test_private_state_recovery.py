import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from editorial_dashboard import review, storage, website_settings
from private_library.contracts import (
    DiscoverySnapshot, Extraction, KnowledgeUnit, Observation, Page, Rights, SourceIdentity,
)
from private_library.sqlite_registry import SQLiteRegistry


def snapshot(source, destination):
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(destination)) as restored:
            original.backup(restored)
            if restored.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("invalid restored archive")
            if restored.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("invalid restored references")


class PrivateStateRecoveryTests(unittest.TestCase):
    def test_quiesced_two_store_restore_preserves_rights_and_editorial_history(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        source_dir, restore_dir = root / "source", root / "restore"
        source_dir.mkdir(mode=0o700)
        restore_dir.mkdir(mode=0o700)
        source_registry = source_dir / "registry.db"
        source_editorial = source_dir / "editorial.db"
        mime = "text/plain"
        rights = Rights("owned", "internal", True, "denied")
        observation = Observation(SourceIdentity("synthetic-drive", "sample"), "1", mime)
        with SQLiteRegistry(source_registry, scope="synthetic-root", supported_mime_types={mime}) as registry:
            entry, = registry.reconcile(DiscoverySnapshot("synthetic-root", 1, True, (observation,)))
            registry.set_rights(entry.source_id, "1", rights)
            lease = registry.claim(entry.source_id)
            unit = KnowledgeUnit("unit", "Synthetic technical evidence.", Page(1))
            registry.complete(lease, Extraction(observation.identity, "1", "test-v1", (unit,)))

        with patch.multiple(storage, ROOT=source_dir, DATABASE=source_editorial):
            storage.initialize()
            review.initialize_review()
            website_settings.initialize_settings()
            draft = storage.create_draft("Synthetic queue", unit.text)
            review.transition(draft["id"], 1, "submit")
            review.transition(draft["id"], 1, "approve")
            storage.save_draft(draft["title"], "Revised synthetic evidence.", 1, draft["id"])
            current = website_settings.get_settings()
            website_settings.save_settings({**current["configuration"], "homepage_heading": "Synthetic"}, 1)

        restore_registry = restore_dir / source_registry.name
        restore_editorial = restore_dir / source_editorial.name
        snapshot(source_registry, restore_registry)
        snapshot(source_editorial, restore_editorial)

        with SQLiteRegistry(restore_registry, scope="synthetic-root", supported_mime_types={mime}) as registry:
            self.assertEqual(registry.get_revision(entry.source_id, "1").rights, rights)
            restored, = registry.read_units(entry.source_id, "1")
            self.assertEqual((restored.unit, restored.classification_status), (unit, "unclassified"))
        with patch.multiple(storage, ROOT=restore_dir, DATABASE=restore_editorial):
            revisions = storage.get_revisions(draft["id"])
            self.assertEqual([item["revision"] for item in revisions], [2, 1])
            self.assertEqual(review.get_review(draft["id"])["state"], "draft")
            self.assertEqual(website_settings.get_settings()["revision"], 2)
            with storage.connect() as db:
                self.assertEqual(db.execute("SELECT state FROM editorial_reviews").fetchone()[0], "approved")
