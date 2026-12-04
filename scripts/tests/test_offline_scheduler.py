from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from private_library.contracts import DiscoverySnapshot, Extraction, KnowledgeUnit, Observation, Page, Rights, SourceIdentity
from private_operations.intake import Policy
from private_operations.intake import PROVIDER, SCOPE, RetryableSyntheticRead
from private_operations.scheduler import OfflineScheduler


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "registry.db"
        self.now = 1
        self.policy = Policy(lease_seconds=4, retry_base_seconds=2, max_attempts=2)
        self.identity = SourceIdentity(PROVIDER, "fixture-hidden")
        self.rights = Rights("owned", "internal", True, "denied")

    def open(self, **options):
        return OfflineScheduler(self.path, supported_mime_types={"text/plain"}, clock=lambda: self.now,
                                policy=self.policy, **options)

    def seed(self, queue, revision="1", name=None):
        source = self.identity if name is None else SourceIdentity(PROVIDER, name)
        result, = queue.reconcile(DiscoverySnapshot(
            SCOPE, self.now, False, (Observation(source, revision, "text/plain"),),
        ))
        queue.set_rights(result.source_id, revision, self.rights)
        return result.source_id

    @staticmethod
    def extract(lease):
        return Extraction(lease.identity, lease.revision, "fixture-v1",
                          (KnowledgeUnit("unit", "Private fixture wording.", Page(1)),))

    def test_due_idempotency_and_lease_recovery_after_interrupt(self):
        with self.open() as queue:
            source = self.seed(queue)
            task = queue.enqueue(source, "1", due_at=2)
            self.assertEqual(queue.enqueue(source, "1", due_at=30), task)
            self.assertEqual(queue.run_due(self.extract), {})
            self.now = 2
            def interrupt(_):
                raise KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                queue.run_due(interrupt)
        with self.open() as queue:
            self.now = 5
            self.assertEqual(queue.run_due(self.extract), {})
            self.now = 6
            self.assertEqual(queue.run_due(self.extract), {"completed": 1})
            self.assertEqual(len(queue.read_units(source, "1")), 1)
            report = queue.queue_snapshot()
            self.assertEqual(report["counts"], {"completed": 1})
            self.assertIn("lease_expired", {item["event"] for item in report["events"]})
            self.assertNotIn("fixture-hidden", repr(report))
            self.assertEqual(queue._db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_completed_registry_commit_reconciles_after_queue_ack_is_lost(self):
        with self.open() as queue:
            source = self.seed(queue)
            queue.enqueue(source, "1", due_at=1)
            task = queue.claim_due()
            lease = queue.claim(source, expected_revision="1", deadline=task.expires_at)
            queue.complete(lease, self.extract(lease))
        self.now = 5
        with self.open() as queue:
            self.assertEqual(queue.run_due(lambda _: self.fail("already committed")), {"completed": 1})
            self.assertEqual(queue._finish(task, "held"), "stale_task")
            self.assertEqual(len(queue.read_units(source, "1")), 1)

    def test_retry_backoff_and_terminal_hold(self):
        def transient(_):
            raise RetryableSyntheticRead
        with self.open(capacity=1) as queue:
            source = self.seed(queue)
            queue.enqueue(source, "1", due_at=1)
            self.assertEqual(queue.run_due(transient), {"retry_deferred": 1})
            self.now = 2
            self.assertEqual(queue.run_due(transient), {})
            self.now = 3
            self.assertEqual(queue.run_due(transient), {"retry_exhausted": 1})
            self.now = 4
            source = self.seed(queue, name="other")
            with self.assertRaisesRegex(ValueError, "capacity"):
                queue.enqueue(source, "1", due_at=4)

    def test_stale_revision_and_revoked_rights_never_reach_extraction(self):
        with self.open() as queue:
            source = self.seed(queue)
            queue.enqueue(source, "1", due_at=1)
            self.now = 2
            self.seed(queue, revision="2")
            queue.enqueue(source, "2", due_at=2)
            queue.set_rights(source, "2", Rights())
            self.assertEqual(queue.run_due(lambda _: self.fail("access denied")), {"fenced": 1, "held": 1})

    def test_concurrent_workers_only_one_claims_and_commits(self):
        with self.open() as queue:
            source = self.seed(queue)
            queue.enqueue(source, "1", due_at=1)
        barrier = Barrier(2, timeout=5)
        def worker():
            with self.open() as queue:
                barrier.wait()
                return queue.run_due(self.extract)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [job.result(6) for job in [pool.submit(worker), pool.submit(worker)]]
        self.assertCountEqual(results, [{"completed": 1}, {}])

    def test_process_exit_recovers_the_exact_claim(self):
        import subprocess
        import sys

        with self.open() as queue:
            source = self.seed(queue)
            queue.enqueue(source, "1", due_at=1)
        child = """
import os, sys
from private_operations.intake import Policy
from private_operations.scheduler import OfflineScheduler
with OfflineScheduler(sys.argv[1], supported_mime_types={"text/plain"}, clock=lambda: 1,
                      policy=Policy(lease_seconds=4)) as queue:
    queue.run_due(lambda lease: os._exit(37))
"""
        result = subprocess.run([sys.executable, "-c", child, str(self.path)], timeout=10, check=False)
        self.assertEqual(result.returncode, 37)
        self.now = 5
        with self.open() as queue:
            self.assertEqual(queue.run_due(self.extract), {"completed": 1})
            self.assertEqual(queue._db.execute("PRAGMA foreign_key_check").fetchall(), [])
