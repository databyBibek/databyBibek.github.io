from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
from threading import Barrier
import unittest

from private_library.contracts import (
    DiscoverySnapshot, Extraction, ImageRegion, KnowledgeUnit, Observation, Page, Rights,
    SheetRange, Slide, SourceIdentity, TextSpan, TimeRange, Unavailable,
)
from private_library.sqlite_registry import LeaseRejected, SQLiteRegistry


DOC = "application/vnd.google-apps.document"
GRANT = Rights("owned", "internal", True, "denied")
DIGEST = hashlib.sha256(b"synthetic exact bytes").hexdigest()


def observation(name, revision="1", mime=DOC, digest=None):
    return Observation(SourceIdentity("synthetic-drive", name), revision, mime,
                       "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z", digest)


def extraction(lease, *units, digest=None):
    units = units or (KnowledgeUnit("unit", "Synthetic unclassified text.", TextSpan(0, 12)),)
    return Extraction(lease.identity, lease.revision, "synthetic-v1", units, digest)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / "registry.sqlite3"
        self.now = 2_000_000
        self.registry = self.open_registry()
        self.addCleanup(self.registry.close)
        self.scan_number = 0

    def open_registry(self, scope="synthetic-root"):
        return SQLiteRegistry(self.file, scope=scope, supported_mime_types={DOC}, clock=lambda: self.now)

    def scan(self, *items, complete=True, unavailable=()):
        self.scan_number += 1
        return self.registry.reconcile(DiscoverySnapshot(
            "synthetic-root", self.scan_number, complete, items, unavailable,
        ))

    def authorize(self, row):
        self.registry.set_rights(row.source_id, row.revision, GRANT)
        return self.registry.claim(row.source_id)

    def test_revision_history_reopen_and_unchanged_skip(self):
        first, = self.scan(observation("item"))
        self.assertEqual((first.change, first.status), ("new", "held"))
        self.assertIsNone(self.registry.claim(first.source_id))
        lease = self.authorize(first)
        self.assertEqual(self.registry.complete(lease, extraction(lease)), "completed")

        same, = self.scan(observation("item"))
        self.assertEqual((same.change, same.status), ("unchanged", "completed"))
        self.assertIsNone(self.registry.claim(first.source_id))
        modified, = self.scan(observation("item", "2"))
        self.assertEqual((modified.source_id, modified.change, modified.status),
                         (first.source_id, "modified", "held"))
        self.assertIsNone(self.registry.claim(modified.source_id))

        with self.open_registry() as reopened:
            old = reopened.get_revision(first.source_id, "1")
            self.assertFalse(old.current)
            self.assertEqual(old.status, "completed")
            self.assertEqual(old.extractor_version, "synthetic-v1")
            self.assertEqual(old.created_at, "2026-01-01T00:00:00Z")
            stored, = reopened.read_units(first.source_id, "1")
            self.assertEqual(stored.classification_status, "unclassified")
            self.assertIsNone(stored.taxonomy_version)
            self.assertEqual(stored.unit.location, TextSpan(0, 12))
            self.assertEqual([event for _, event in reopened.history(first.source_id, "1")],
                             ["new", "rights_changed", "claimed", "completed"])

    def test_exact_duplicates_preflight_and_at_completion_keep_explicit_rights(self):
        original, known, late = self.scan(
            observation("original", digest=DIGEST),
            observation("same", digest=DIGEST),
            observation("late"),
        )
        lease = self.authorize(original)
        self.registry.complete(lease, extraction(lease, digest=DIGEST))
        self.assertIsNone(self.registry.claim(known.source_id))
        self.assertIsNone(self.authorize(known))
        lease = self.authorize(late)
        self.assertEqual(self.registry.complete(lease, extraction(lease, digest=DIGEST)), "duplicate")
        for row in (known, late):
            state = self.registry.get_revision(row.source_id, "1")
            self.assertEqual(state.duplicate_of, (original.source_id, "1"))
            self.assertEqual(state.status, "duplicate")
            self.assertEqual(state.rights.publication, "denied")
            self.assertEqual(self.registry.read_units(row.source_id, "1"), ())
        self.assertNotEqual(known.source_id, original.source_id)
        self.assertIsNone(self.registry.get_revision(known.source_id, "1").extractor_version)
        self.assertEqual(self.registry.get_revision(late.source_id, "1").extractor_version, "synthetic-v1")

    def test_partial_absence_explicit_availability_and_restoration(self):
        a, b, c = self.scan(observation("a"), observation("b"), observation("c"))
        active = self.authorize(a)
        self.assertEqual(self.scan(complete=False), ())
        self.assertEqual(self.registry.get_revision(a.source_id, "1").availability, "available")
        outcomes = self.scan(unavailable=(
            Unavailable(observation("b").identity, "deleted"),
            Unavailable(observation("c").identity, "inaccessible"),
        ))
        self.assertEqual({item.change for item in outcomes}, {"missing", "deleted", "inaccessible"})
        with self.assertRaises(LeaseRejected):
            self.registry.complete(active, extraction(active))
        self.assertEqual(self.registry.get_revision(a.source_id, "1").status, "failed")
        self.assertEqual(self.registry.get_revision(b.source_id, "1").availability, "deleted")
        self.assertEqual(self.registry.get_revision(c.source_id, "1").availability, "inaccessible")
        restored, = self.scan(observation("a"), complete=False)
        self.assertEqual((restored.source_id, restored.change), (a.source_id, "unchanged"))
        self.assertIsNotNone(self.registry.claim(a.source_id, retry_failed=True))

    def test_unsupported_and_uncertain_authorization_cannot_be_claimed(self):
        supported, unknown = self.scan(observation("a"), observation("pdf", mime="application/pdf"))
        for rights in (Rights("unknown", "internal", True), Rights("owned", "unknown", True),
                       Rights("owned", "restricted", True), Rights("owned", "public", False, "authorized")):
            self.registry.set_rights(supported.source_id, "1", rights)
            self.assertIsNone(self.registry.claim(supported.source_id))
        self.assertEqual(unknown.status, "unsupported")
        self.assertIsNone(self.authorize(unknown))

    def test_revocation_fences_worker_and_private_reads(self):
        row, = self.scan(observation("item"))
        lease = self.authorize(row)
        self.registry.set_rights(row.source_id, "1", Rights())
        with self.assertRaises(LeaseRejected):
            self.registry.complete(lease, extraction(lease))
        with self.assertRaises(PermissionError):
            self.registry.read_units(row.source_id, "1")

    def test_unavailable_completed_evidence_survives_but_read_is_held(self):
        row, = self.scan(observation("item"))
        lease = self.authorize(row)
        self.registry.complete(lease, extraction(lease))
        self.scan()
        with self.assertRaises(PermissionError):
            self.registry.read_units(row.source_id, "1")
        self.scan(observation("item"))
        units = self.registry.read_units(row.source_id, "1")
        self.assertEqual(units[0].unit.text, "Synthetic unclassified text.")
        self.assertIsNone(self.registry.claim(row.source_id))

    def test_concurrent_claim_expiration_retry_and_stale_completion(self):
        row, = self.scan(observation("item"))
        self.registry.set_rights(row.source_id, "1", GRANT)
        old = self.registry.claim(row.source_id, lease_seconds=5)
        with self.open_registry() as other:
            self.assertIsNone(other.claim(row.source_id))
            self.now += 5
            with self.assertRaises(LeaseRejected):
                self.registry.complete(old, extraction(old))
            replacement = other.claim(row.source_id)
            self.assertNotEqual(old.token, replacement.token)
            with self.assertRaises(LeaseRejected):
                self.registry.fail(old, "read_failed")
            other.fail(replacement, "extract_failed")
        self.assertIsNone(self.registry.claim(row.source_id))
        retry = self.registry.claim(row.source_id, retry_failed=True)
        self.assertEqual(self.registry.complete(retry, extraction(retry)), "completed")
        self.assertIn("interrupted", [event for _, event in self.registry.history(row.source_id, "1")])

    def test_workers_racing_for_a_revision_get_a_single_lease(self):
        row, = self.scan(observation("item"))
        self.registry.set_rights(row.source_id, "1", GRANT)
        ready = Barrier(2, timeout=5)

        def worker():
            with self.open_registry() as registry:
                ready.wait()
                return registry.claim(row.source_id)

        with ThreadPoolExecutor(max_workers=2) as workers:
            leases = list(workers.map(lambda _: worker(), range(2)))
        self.assertEqual(sum(lease is not None for lease in leases), 1)

    def test_new_revision_and_fingerprint_conflict_rollback(self):
        row, = self.scan(observation("item", digest=DIGEST))
        lease = self.authorize(row)
        with self.assertRaisesRegex(ValueError, "fingerprint conflicts"):
            self.registry.complete(lease, extraction(lease, digest="0" * 64))
        self.assertEqual(self.registry.get_revision(row.source_id, "1").status, "processing")
        self.scan(observation("item", "2"))
        with self.assertRaises(LeaseRejected):
            self.registry.complete(lease, extraction(lease))
        with self.assertRaisesRegex(ValueError, "past source revision"):
            self.scan(observation("new"), observation("item", "1"))
        fresh, = self.scan(observation("new"), complete=False)
        self.assertEqual(fresh.change, "new")

    def test_units_atomic_and_typed_provenance_round_trips(self):
        row, = self.scan(observation("item"))
        lease = self.authorize(row)
        units = tuple(KnowledgeUnit(str(index), "Synthetic evidence.", loc, "uncertain")
                      for index, loc in enumerate((Page(1), SheetRange("Synthetic", "A1:B2"), Slide(2),
                                                   ImageRegion(1, 2, 3, 4), TimeRange(10, 20))))
        with self.assertRaises(sqlite3.IntegrityError):
            self.registry.complete(lease, extraction(lease, units[0], units[0]))
        self.assertEqual(self.registry.read_units(row.source_id, "1"), ())
        self.registry.complete(lease, extraction(lease, *units))
        self.assertEqual(tuple(item.unit for item in self.registry.read_units(row.source_id, "1")), units)

    def test_stale_scope_and_duplicate_snapshot_rejected(self):
        self.scan(observation("item"))
        with self.assertRaisesRegex(ValueError, "stale"):
            self.registry.reconcile(DiscoverySnapshot("synthetic-root", 1, True, ()))
        with self.assertRaisesRegex(ValueError, "scope"):
            self.registry.reconcile(DiscoverySnapshot("other", 2, True, ()))
        with self.assertRaisesRegex(ValueError, "Repeated identity"):
            self.scan(observation("item"), observation("item", "2"))
        with self.assertRaisesRegex(ValueError, "different discovery scope"):
            self.open_registry(scope="other")

    def test_untrusted_locations_rejected_and_file_permissions(self):
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        with tempfile.TemporaryDirectory() as shared:
            os.chmod(shared, 0o755)
            with self.assertRaises(PermissionError):
                SQLiteRegistry(Path(shared) / "registry", scope="synthetic-root", supported_mime_types={DOC})
        symlink = self.file.with_name("linked.sqlite3")
        symlink.symlink_to(self.file)
        with self.assertRaises(PermissionError):
            SQLiteRegistry(symlink, scope="synthetic-root", supported_mime_types={DOC})
        with self.assertRaisesRegex(ValueError, "outside Git checkouts"):
            SQLiteRegistry(Path(__file__).resolve().parent / "blocked.sqlite3",
                           scope="synthetic-root", supported_mime_types={DOC})
