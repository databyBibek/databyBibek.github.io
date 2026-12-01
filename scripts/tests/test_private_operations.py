"""Phase I fixtures use only temporary owner-only synthetic registries."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from private_library.contracts import (
    DiscoverySnapshot, DocumentLines, Extraction, KnowledgeUnit, Observation, Rights,
    SourceIdentity, TextSpan, Unavailable,
)
from private_library.document_bridge import project_document
from private_library.sqlite_registry import LeaseRejected
from document_intake.contracts import Source
from document_intake.engine import DocumentExtractor
from private_operations.intake import (
    Policy, PROVIDER, Report, RetryableSyntheticRead, SCOPE, SyntheticOperationsRegistry, run_synthetic_tick,
)


MIME = "text/plain"
RIGHTS = Rights("owned", "internal", True, "denied")
SYNTHETIC_MARKER = "DO_NOT_LOG_SYNTHETIC_PHASE_I"


def item(name="alpha", version="v1"):
    return Observation(SourceIdentity(PROVIDER, name), version, MIME)


def synthetic_extraction(lease):
    return Extraction(lease.identity, lease.revision, "synthetic-extractor-v1", (
        KnowledgeUnit("part-1", SYNTHETIC_MARKER, TextSpan(0, len(SYNTHETIC_MARKER))),
    ))


class PrivateOperationsTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_000
        owner_only = tempfile.TemporaryDirectory()
        self.addCleanup(owner_only.cleanup)
        self.path = Path(owner_only.name) / "registry.sqlite3"
        self.registry = self.open_registry()
        self.addCleanup(self.registry.close)
        self.policy = Policy(
            cadence_seconds=1, lease_seconds=10, retry_base_seconds=4, retry_cap_seconds=6,
            freshness_seconds=20, max_jobs=1,
        )

    def open_registry(self):
        return SyntheticOperationsRegistry(self.path, supported_mime_types={MIME}, clock=lambda: self.now)

    def snapshot(self, *items, complete=True, unavailable=(), stamp=None):
        return DiscoverySnapshot(SCOPE, self.now if stamp is None else stamp, complete, items, unavailable)

    def prime(self, *items):
        outcomes = self.registry.reconcile(self.snapshot(*items, stamp=self.now - 1))
        for result in outcomes:
            self.registry.set_rights(result.source_id, result.revision, RIGHTS)
        return outcomes

    def tick(self, snapshot, extract=synthetic_extraction):
        return run_synthetic_tick(self.registry, snapshot, extract, policy=self.policy)

    def test_schedule_survives_reopen_work_is_bounded_and_unchanged_is_not_extracted_again(self):
        a, b = item("alpha"), item("beta")
        a_record, b_record = self.prime(a, b)
        outcome = self.tick(self.snapshot(a, b))
        self.assertEqual((outcome.status, outcome.completed, outcome.job_limit), ("ran", 1, 1))
        with self.open_registry() as reopened:
            outcome = run_synthetic_tick(reopened, self.snapshot(a, b), self.unexpected, policy=self.policy)
            self.assertEqual(outcome.status, "not_due")
            self.now += 1
            outcome = run_synthetic_tick(reopened, self.snapshot(a, b), synthetic_extraction, policy=self.policy)
            self.assertEqual((outcome.completed, outcome.already_complete), (1, 1))
        for record in (a_record, b_record):
            unit, = self.registry.read_units(record.source_id, record.revision)
            self.assertEqual(unit.classification_status, "unclassified")
            self.assertEqual(unit.unit.text, SYNTHETIC_MARKER)

    def test_retries_back_off_cap_and_stop_with_durable_budget(self):
        source = item()
        record, = self.prime(source)
        failures = []

        def read_error(lease):
            failures.append(self.now)
            raise RetryableSyntheticRead(SYNTHETIC_MARKER)

        self.assertEqual(self.tick(self.snapshot(source), read_error).transient_failure, 1)
        self.now += 3
        self.assertEqual(self.tick(self.snapshot(source), self.unexpected).retry_deferred, 1)
        self.now += 1
        self.assertEqual(self.tick(self.snapshot(source), read_error).transient_failure, 1)
        self.now += 5
        self.assertEqual(self.tick(self.snapshot(source), self.unexpected).retry_deferred, 1)
        self.now += 1
        self.assertEqual(self.tick(self.snapshot(source), read_error).transient_failure, 1)
        self.now += 999
        with self.open_registry() as reopened:
            result = run_synthetic_tick(reopened, self.snapshot(source), self.unexpected, policy=self.policy)
            self.assertEqual(result.retry_exhausted, 1)
            self.assertEqual(reopened.get_revision(record.source_id, record.revision).status, "failed")
        self.assertEqual(failures, [1000, 1004, 1010])

    def test_live_lease_is_not_reused_and_interrupted_lease_is_recovered(self):
        source = item()
        record, = self.prime(source)
        interrupted = []

        def interrupt(lease):
            interrupted.append(lease)
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.tick(self.snapshot(source), interrupt)
        abandoned, = interrupted
        self.now += 1
        self.assertEqual(self.tick(self.snapshot(source), self.unexpected).running, 1)
        self.now = abandoned.expires_at
        outcome = self.tick(self.snapshot(source))
        self.assertEqual((outcome.recovered, outcome.completed), (1, 1))
        with self.assertRaises(LeaseRejected):
            self.registry.complete(abandoned, synthetic_extraction(abandoned))

    def test_partial_inventory_and_revocation_never_process_or_erase_private_evidence(self):
        source = item()
        record, = self.prime(source)
        self.assertEqual(self.tick(self.snapshot(complete=False), self.unexpected).observations, 0)
        self.assertEqual(self.registry.get_revision(record.source_id, record.revision).availability, "available")
        self.now += 1

        def revoke(lease):
            self.registry.set_rights(lease.source_id, lease.revision, Rights())
            return synthetic_extraction(lease)

        self.assertEqual(self.tick(self.snapshot(source), revoke).fenced, 1)
        self.now += 1
        self.assertEqual(self.tick(self.snapshot(source), self.unexpected).held, 1)
        self.assertEqual(self.registry.get_revision(record.source_id, record.revision).status, "held")

    def test_modified_source_requires_fresh_rights_and_invalid_payload_is_held(self):
        previous = item(version="v1")
        record, = self.prime(previous)
        latest = item(version="v2")
        self.assertEqual(self.tick(self.snapshot(latest), self.unexpected).held, 1)
        self.assertFalse(self.registry.get_revision(record.source_id, record.revision).current)
        self.registry.set_rights(record.source_id, latest.revision, RIGHTS)
        self.now += 1

        def wrong_revision(lease):
            return replace(synthetic_extraction(lease), revision=previous.revision)

        self.assertEqual(self.tick(self.snapshot(latest), wrong_revision).fenced, 1)
        self.now += 1
        self.assertEqual(self.tick(self.snapshot(latest), self.unexpected).held, 1)

    def test_output_and_snapshot_limits_and_non_synthetic_input(self):
        source = item()
        malicious = replace(source, identity=SourceIdentity("not-synthetic", SYNTHETIC_MARKER))
        for snapshot in (
            self.snapshot(malicious),
            self.snapshot(unavailable=(Unavailable(malicious.identity, "deleted"),)),
            self.snapshot(source, stamp=self.now + 1),
            self.snapshot(source, stamp=self.now - self.policy.freshness_seconds - 1),
        ):
            self.assertEqual(self.tick(snapshot, self.unexpected).status, "invalid_snapshot")
        limit = replace(self.policy, max_observations=1)
        self.assertEqual(run_synthetic_tick(self.registry, self.snapshot(source, item("beta")),
                                           self.unexpected, policy=limit).status, "invalid_snapshot")
        record, = self.prime(source)
        limit = replace(self.policy, max_text_bytes_per_job=1)
        result = run_synthetic_tick(self.registry, self.snapshot(source), synthetic_extraction, policy=limit)
        self.assertEqual(result.permanent_failure, 1)
        self.assertEqual(self.registry.read_units(record.source_id, record.revision), ())

    def test_lock_is_nonblocking_and_operational_report_is_sanitized(self):
        source = item(SYNTHETIC_MARKER)
        self.prime(source)
        with self.registry._batch_lock() as locked, self.open_registry() as reopened:
            self.assertTrue(locked)
            result = run_synthetic_tick(reopened, self.snapshot(source), self.unexpected, policy=self.policy)
            self.assertEqual(result.status, "busy")

        def failure(lease):
            raise RuntimeError(SYNTHETIC_MARKER)

        output, error = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            result = self.tick(self.snapshot(source), failure)
        self.assertEqual(output.getvalue() + error.getvalue(), "")
        serialized = result.to_json()
        self.assertNotIn(SYNTHETIC_MARKER, serialized)
        self.assertEqual(json.loads(serialized)["permanent_failure"], 1)
        self.now += 1
        self.assertEqual(self.tick(self.snapshot(source), self.unexpected).held, 1)
        with self.assertRaises(ValueError):
            Report("ran", completed=SYNTHETIC_MARKER).to_json()

    def test_real_local_rendition_bridge_preserves_original_digest_and_typed_provenance(self):
        payload = SYNTHETIC_MARKER.encode()
        source = replace(item(), exact_sha256=sha256(payload).hexdigest())
        record, = self.prime(source)

        def extract(lease):
            identity = Source(lease.identity.provider, lease.identity.file_id, lease.revision)
            rendition = DocumentExtractor().extract(identity, payload, filename="synthetic.txt")
            return project_document(lease, rendition)

        report = self.tick(self.snapshot(source), extract)
        self.assertEqual(report.completed, 1)
        stored, = self.registry.read_units(record.source_id, record.revision)
        self.assertEqual(stored.unit.location, DocumentLines(1, 1))
        self.assertEqual(stored.unit.text, SYNTHETIC_MARKER)
        self.assertEqual(self.registry.get_revision(record.source_id, record.revision).exact_sha256,
                         source.exact_sha256)
        self.assertNotIn(SYNTHETIC_MARKER, report.to_json())

    def test_duplicate_preflight_respects_registry_gate(self):
        digest = sha256(SYNTHETIC_MARKER.encode()).hexdigest()
        source = replace(item(), exact_sha256=digest)
        duplicate = replace(item("beta"), exact_sha256=digest)
        _, duplicate_record = self.prime(source, duplicate)
        self.assertEqual(self.tick(self.snapshot(source, duplicate)).completed, 1)
        self.now += 1
        report = self.tick(self.snapshot(source, duplicate), self.unexpected)
        self.assertEqual((report.already_complete, report.duplicate), (1, 1))
        self.assertEqual(self.registry.read_units(duplicate_record.source_id, duplicate_record.revision), ())

    @staticmethod
    def unexpected(_lease):
        raise AssertionError("Unexpected extraction.")
