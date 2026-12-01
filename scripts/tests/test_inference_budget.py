from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from inference_broker import ApprovedProvider, InferenceBroker, InferenceLimits, InferenceStatus, ProviderOutput, SyntheticRequest
from inference_budget import SQLiteBudget


class Echo:
    def infer(self, request):
        return ProviderOutput(request.text)


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "budget.db"
        self.limits = InferenceLimits(4, 16, 16, 32, 12)
        SQLiteBudget(self.path).initialize(self.limits)

    def broker(self, limits=None, adapter=None):
        return InferenceBroker(limits or self.limits, {"fixture": ApprovedProvider("echo", adapter or Echo(), 3)},
                               enabled=True, budget=SQLiteBudget(self.path))

    def call(self, broker):
        return broker.infer("fixture", "echo", SyntheticRequest("test", 8)).status

    def test_atomic_reservations_survive_reopen_and_concurrent_connections(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(self.call, [self.broker() for _ in range(12)]))
        self.assertEqual(results.count(InferenceStatus.COMPLETE), 4)
        self.assertEqual(results.count(InferenceStatus.BUDGET_EXHAUSTED), 8)
        self.assertEqual(self.broker().usage.requests, 4)
        self.assertEqual(self.broker().usage.reserved_output_bytes, 32)
        self.assertEqual(self.broker().usage.reserved_cost_units, 12)
        self.assertEqual(self.call(self.broker()), InferenceStatus.BUDGET_EXHAUSTED)

    def test_failure_reserves_and_policy_change_is_fail_closed(self):
        class Failing:
            def infer(self, request):
                raise RuntimeError("synthetic adapter interrupted")

        self.assertEqual(self.call(self.broker(adapter=Failing())), InferenceStatus.PROVIDER_FAILED)
        self.assertEqual(self.broker().usage.requests, 1)
        self.assertEqual(self.call(self.broker(replace(self.limits, max_requests=100))),
                         InferenceStatus.BUDGET_UNAVAILABLE)
        self.assertEqual(self.broker().usage.requests, 1)

    def test_bad_database_never_reaches_provider(self):
        self.path.write_bytes(b"corrupt")
        self.path.chmod(0o600)
        self.assertEqual(self.call(self.broker()), InferenceStatus.BUDGET_UNAVAILABLE)

    def test_missing_ledger_does_not_reset_budget(self):
        self.path.unlink()
        self.assertEqual(self.call(self.broker()), InferenceStatus.BUDGET_UNAVAILABLE)
        self.assertFalse(self.path.exists())

    def test_recovery_reconciliation_never_reduces_usage(self):
        from inference_broker import InferenceUsage
        ledger = SQLiteBudget(self.path)
        self.assertEqual(self.call(self.broker()), InferenceStatus.COMPLETE)
        self.assertEqual(ledger.reconcile_recovery(self.limits, InferenceUsage()), InferenceUsage(1, 8, 3))
        self.assertEqual(ledger.reconcile_recovery(self.limits, InferenceUsage(4, 32, 12)), InferenceUsage(4, 32, 12))
        self.assertEqual(self.call(self.broker()), InferenceStatus.BUDGET_EXHAUSTED)
        with self.assertRaisesRegex(ValueError, "trusted_usage_required"):
            ledger.reconcile_recovery(self.limits, None)
        self.assertEqual(self.broker().usage, InferenceUsage(4, 32, 12))

    def test_initialized_ledger_with_missing_policy_row_holds(self):
        from contextlib import closing
        import sqlite3

        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("DELETE FROM inference_budget")
        self.assertEqual(self.call(self.broker()), InferenceStatus.BUDGET_UNAVAILABLE)

    def test_pilot_reconciles_stale_budget_before_dispatch(self):
        from private_pilot.commission import exercise_budget

        exercise_budget(self.path.parent)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
