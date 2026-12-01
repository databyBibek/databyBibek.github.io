from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from editorial_dashboard import storage
from editorial_dashboard.catalog import catalog_history, save_catalog
from private_library.contracts import Rights
from private_library.sqlite_registry import LeaseRejected, SQLiteRegistry
from private_operations.drive_boundary import DriveBoundary, DriveEntry


class FakeDrive:
    entry = DriveEntry("fixture", "scope", "1", "text/plain")
    fail_after_read = False
    reads = 0

    def manifest(self, folder, limit):
        return (self.entry, replace(self.entry, file_id="outside", parent_id="elsewhere"))

    def metadata(self, file_id):
        return self.entry

    def download(self, file_id, version, max_bytes):
        self.reads += 1
        if self.fail_after_read:
            self.entry = replace(self.entry, version="2")
        return b"synthetic bytes"


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_drive_lease_folder_revision_and_limits(self):
        provider = FakeDrive()
        reader = DriveBoundary(provider, "scope", frozenset({"text/plain"}))
        with SQLiteRegistry(self.root / "registry", scope="private-drive",
                            supported_mime_types={"text/plain"}) as registry:
            snapshot = reader.discover(1)
            self.assertFalse(snapshot.complete)
            item, = registry.reconcile(snapshot)
            self.assertIsNone(registry.claim(item.source_id))
            registry.set_rights(item.source_id, "1", Rights("owned", "internal", True, "denied"))
            lease = registry.claim(item.source_id)
            self.assertEqual(reader.read(registry, lease), b"synthetic bytes")
            with self.assertRaisesRegex(ValueError, "drive_payload_invalid"):
                DriveBoundary(provider, "scope", frozenset({"text/plain"}), max_bytes=2).read(registry, lease)
            provider.fail_after_read = True
            with self.assertRaises(PermissionError):
                reader.read(registry, lease)
            registry.set_rights(item.source_id, "1", Rights())
            with self.assertRaises(LeaseRejected):
                reader.read(registry, lease)
            self.assertEqual(provider.reads, 3)

    def test_private_catalog_history_taxonomy_and_fencing(self):
        with patch.multiple(storage, ROOT=self.root, DATABASE=self.root / "editorial"):
            storage.initialize()
            data = dict(seo_title="Synthetic", description="", series="", tags=["queue"], categories=[])
            first = save_catalog("articles", "1", data, 0)
            self.assertEqual(first["revision"], 1)
            with self.assertRaisesRegex(ValueError, "unknown_category"):
                save_catalog("articles", "1", dict(data, categories=["D09-fake"]), 1)
            with self.assertRaisesRegex(ValueError, "stale_catalog_revision"):
                save_catalog("articles", "1", data, 0)
            changed = dict(data, categories=["D01-networking-fundamentals"])
            self.assertEqual(save_catalog("articles", "1", changed, 1)["revision"], 2)
            self.assertEqual([item["payload"] for item in catalog_history("articles", "1")], [changed, data])
            save_catalog("pages", "about", dict(title="About", markdown="Private", seo_title="", description=""), 0)
            save_catalog("media", "fixture", dict(title="Media", alt="Diagram", caption="", private_asset_id="asset-1"), 0)
            self.assertEqual(len(catalog_history("media", "fixture")), 1)

    def test_google_requests_are_read_only_finite_and_field_limited(self):
        from private_operations.drive_boundary import GoogleDriveFiles

        calls = []
        def get(path, params, *, max_bytes):
            calls.append((path, params, max_bytes))
            if params.get("alt") == "media":
                return b"fixture"
            item = dict(id="fixture", parents=["scope"], mimeType="text/plain", version="1", trashed=False)
            if path.endswith("/fixture"):
                return item
            return {"files": [item]}

        transport = GoogleDriveFiles(get)
        self.assertEqual(transport.manifest("scope", 10)[0], transport.metadata("fixture"))
        self.assertEqual(transport.download("fixture", "1", 30), b"fixture")
        self.assertNotIn("name", calls[0][1]["fields"])
        self.assertEqual(calls[-1], ("/drive/v3/files/fixture", {"alt": "media"}, 30))
        with self.assertRaises(ValueError):
            transport.manifest("invalid scope", 10)

    def test_synthetic_raster_import_deduplicates_stripped_preview(self):
        from base64 import b64encode
        from io import BytesIO
        from PIL import Image, PngImagePlugin

        from editorial_dashboard.media_catalog import import_synthetic_raster

        def fixture(label):
            metadata = PngImagePlugin.PngInfo()
            metadata.add_text("comment", label)
            out = BytesIO()
            with Image.new("RGB", (8, 8)) as image:
                image.save(out, format="PNG", pnginfo=metadata)
            return b64encode(out.getvalue()).decode("ascii")

        with patch.multiple(storage, ROOT=self.root, DATABASE=self.root / "editorial"):
            with self.assertRaisesRegex(ValueError, "synthetic_media_required"):
                import_synthetic_raster(fixture("one"), synthetic=False)
            first = import_synthetic_raster(fixture("one"), synthetic=True)
            second = import_synthetic_raster(fixture("two"), synthetic=True)
            self.assertEqual(first, second)
            with storage.connect() as db:
                png, = db.execute("SELECT png FROM catalog_rasters").fetchone()
                with Image.open(BytesIO(png)) as image:
                    self.assertEqual(image.info, {})

    def test_catalog_browse_is_paginated_and_never_returns_payloads(self):
        from editorial_dashboard.catalog import list_catalog

        with patch.multiple(storage, ROOT=self.root, DATABASE=self.root / "editorial"):
            storage.initialize()
            payload = dict(title="Synthetic", markdown="Body", seo_title="", description="")
            for index in range(51):
                save_catalog("pages", f"page-{index:02}", payload, 0)
            save_catalog("pages", "page-00", dict(payload, title="Updated"), 1)
            first = list_catalog("pages")
            self.assertEqual(first["items"][0], {"item_key": "page-00", "revision": 2})
            self.assertEqual(first["next_after"], "page-49")
            self.assertEqual(list_catalog("pages", after=first["next_after"]), {
                "items": [{"item_key": "page-50", "revision": 1}], "next_after": None,
            })
            self.assertEqual(list_catalog("media")["items"], [])
