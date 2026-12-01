import stat
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from editorial_dashboard import review, storage, website_settings


class StudioStorageTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())) / "private"
        self.enterContext(patch.multiple(storage, ROOT=root, DATABASE=root / "editorial.db"))
        storage.initialize()
        review.initialize_review()
        website_settings.initialize_settings()

    def test_reopen_keeps_articles_and_revision_specific_review(self):
        first = storage.create_draft("Alpha", "Draft one")
        second = storage.create_draft("Beta", "Draft two")
        review.transition(first["id"], 1, "submit")
        review.transition(first["id"], 1, "approve")
        storage.save_draft("Alpha edited", "**Draft one updated**", 1, first["id"])
        with self.assertRaisesRegex(ValueError, "Stale revision"):
            review.transition(first["id"], 1, "approve")
        storage.initialize()
        review.initialize_review()
        self.assertEqual(review.get_review(first["id"])["state"], "draft")
        self.assertEqual([row["revision"] for row in storage.get_revisions(first["id"])], [2, 1])
        self.assertEqual(storage.get_draft(second["id"])["content"], "Draft two")
        self.assertEqual(stat.S_IMODE(storage.ROOT.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(storage.DATABASE.stat().st_mode), 0o600)

    def test_settings_history_revision_fencing_and_validation(self):
        initial = website_settings.get_settings()
        revised = {**initial["configuration"], "homepage_heading": "Synthetic heading"}
        website_settings.save_settings(revised, 1)
        with self.assertRaisesRegex(ValueError, "Stale configuration revision"):
            website_settings.save_settings(revised, 1)
        with self.assertRaisesRegex(ValueError, "Unexpected configuration fields"):
            website_settings.save_settings({**revised, "permalink": "/changed/"}, 2)
        website_settings.initialize_settings()
        history = website_settings.settings_history()
        self.assertEqual([entry["revision"] for entry in history], [2, 1])
        self.assertEqual(history[0]["configuration"], revised)
        self.assertEqual(history[1]["configuration"], initial["configuration"])

    def test_private_store_rejects_public_or_indirect_locations(self):
        location = storage.ROOT / "redirected.db"
        location.symlink_to(storage.DATABASE)
        with patch.object(storage, "DATABASE", location):
            with self.assertRaisesRegex(PermissionError, "owner-only regular file"):
                storage.get_draft()
        storage.DATABASE.chmod(0o644)
        with self.assertRaisesRegex(PermissionError, "owner-only regular file"):
            storage.get_draft()
        checkout = storage.ROOT / "checkout"
        checkout.mkdir()
        (checkout / ".git").write_text("gitdir: /synthetic")
        with patch.multiple(storage, ROOT=checkout, DATABASE=checkout / "private.db"):
            with self.assertRaisesRegex(PermissionError, "outside Git checkouts"):
                storage.initialize()
        self.assertFalse((checkout / "private.db").exists())
