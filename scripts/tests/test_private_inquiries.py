from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from editorial_dashboard import storage
from editorial_dashboard.inquiries import list_inquiries, seed_inquiry, update_inquiry


class PrivateInquiryTests(unittest.TestCase):
    def test_state_and_history_are_private_and_stale_updates_fail(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        with patch.multiple(storage, ROOT=root, DATABASE=root / "studio.db"):
            self.assertEqual(list_inquiries(), [])
            seed_inquiry()
            seed_inquiry()
            record, = list_inquiries()
            with self.assertRaises(ValueError):
                update_inquiry(record["id"], 1, "archived")
            update_inquiry(record["id"], 1, "reviewed")
            with self.assertRaises(ValueError):
                update_inquiry(record["id"], 1, "reviewed")
            update_inquiry(record["id"], 2, "archived")
            self.assertEqual(list_inquiries()[0]["status"], "archived")
            with storage.connect() as db:
                self.assertEqual([row[0] for row in db.execute(
                    "SELECT status FROM editorial_inquiry_events ORDER BY id"
                )], ["reviewed", "archived"])
