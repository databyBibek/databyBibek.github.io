"""The pilot handles fixture data and never reads a live database or credential."""

from dataclasses import asdict
import io
import os
from pathlib import Path
import shutil
import tarfile
from tempfile import TemporaryDirectory
import unittest

from private_pilot.restore_drill import PilotError, Result, _unpack, rehearse

GPG_PRESENT = shutil.which("gpg", path=os.defpath) and shutil.which("gpgconf", path=os.defpath)
CONFIG = Path(__file__).resolve().parents[1] / "private_pilot" / "deployment"


class PrivatePilotTests(unittest.TestCase):
    @unittest.skipUnless(GPG_PRESENT, "Local GnuPG is optional")
    def test_encrypted_restore_and_tamper_detection_leave_no_archive(self):
        with TemporaryDirectory() as directory:
            result = rehearse(directory)
            self.assertEqual(result, Result(2, 2, 1, True))
            self.assertEqual(list(Path(directory).iterdir()), [])
        self.assertEqual(set(asdict(result)), {
            "stores_restored", "integrity_checks", "cross_store_links_checked", "tamper_rejected",
        })

    def test_shared_and_symlinked_scratch_is_refused(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            shared = root / "shared"
            shared.mkdir()
            shared.chmod(0o755)
            link = root / "link"
            link.symlink_to(root, target_is_directory=True)
            for scratch in (shared, link):
                with self.subTest(scratch=scratch.name), self.assertRaisesRegex(PilotError, "private_scratch_required"):
                    rehearse(scratch)

    def test_unexpected_and_nonregular_members_are_refused_before_any_restore(self):
        for name, kind in (("unexpected.txt", tarfile.REGTYPE), ("registry.sqlite3", tarfile.SYMTYPE)):
            with self.subTest(name=name), TemporaryDirectory() as directory:
                archive = io.BytesIO()
                with tarfile.open(fileobj=archive, mode="w") as writer:
                    member = tarfile.TarInfo(name)
                    member.type = kind
                    member.size = 1 if kind == tarfile.REGTYPE else 0
                    writer.addfile(member, io.BytesIO(b"x"))
                with self.assertRaisesRegex(PilotError, "invalid_archive_members"):
                    _unpack(archive.getvalue(), Path(directory))
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_dormant_templates_expose_only_https_health_and_network_free_restore(self):
        https = (CONFIG / "https-health-only.conf.example").read_text()
        self.assertIn("listen 127.0.0.1:8443 ssl;", https)
        self.assertIn("ssl_protocols TLSv1.2 TLSv1.3;", https)
        self.assertIn("location = /healthz", https)
        self.assertIn("location / { return 404; }", https)
        for unsupported in ("proxy_pass", "fastcgi_pass", "ssl_certificate data:"):
            self.assertNotIn(unsupported, https)
        unit = (CONFIG / "dbb-synthetic-restore.service").read_text()
        for restriction in ("PrivateNetwork=yes", "RestrictAddressFamilies=AF_UNIX",
                            "UMask=0077", "ProtectSystem=strict", "NoNewPrivileges=yes",
                            "MemoryMax=384M", "TimeoutStartSec=120s"):
            self.assertIn(restriction, unit)
        self.assertNotIn("[Install]", unit)
