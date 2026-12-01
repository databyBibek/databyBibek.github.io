from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from private_pilot.platform_recovery import rehearse_platform


@unittest.skipUnless(shutil.which("gpg") and shutil.which("gpgconf"), "local GnuPG is required")
class PlatformRecoveryTests(unittest.TestCase):
    def test_three_store_recovery_checks_tampering_rights_and_stale_budget(self):
        scratch = Path(self.enterContext(TemporaryDirectory()))
        result = rehearse_platform(scratch)
        self.assertEqual(result["stores_restored"], 3)
        self.assertTrue(result["tamper_rejected"])
        self.assertTrue(result["revocations_fenced"])
        self.assertTrue(result["expired_lease_recovered"])
        self.assertTrue(result["consumed_budget_reconciled"])
        self.assertEqual(list(scratch.iterdir()), [])

    def test_interrupted_group_backup_leaves_no_usable_archive(self):
        scratch = Path(self.enterContext(TemporaryDirectory()))
        with patch("private_pilot.platform_recovery._changes_after_snapshot", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                rehearse_platform(scratch)
        self.assertEqual(list(scratch.iterdir()), [])
