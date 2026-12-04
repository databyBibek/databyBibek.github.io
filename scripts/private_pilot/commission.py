"""Local commissioning exercise for built-in synthetic fixtures."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from inference_broker import (
    ApprovedProvider, InferenceBroker, InferenceLimits, InferenceStatus, ProviderOutput,
    SyntheticRequest,
)
from inference_budget import SQLiteBudget
from private_pilot.restore_drill import PilotError, _snapshot, rehearse


class FixtureProvider:
    def __init__(self):
        self.calls = 0

    def infer(self, request):
        self.calls += 1
        return ProviderOutput(request.text)


def exercise_budget(scratch=None):
    limits = InferenceLimits(2, 32, 32, 32, 2)
    request = SyntheticRequest("fixture", 16)
    provider = FixtureProvider()
    providers = {"local": ApprovedProvider("fixture", provider, 1)}

    def submit(ledger):
        broker = InferenceBroker(limits, providers, enabled=True, budget=ledger)
        return broker.infer("local", "fixture", request).status

    with TemporaryDirectory(prefix="dbb-budget-drill-", dir=scratch) as directory:
        root = Path(directory)
        active = SQLiteBudget(root / "active.sqlite3")
        restored = SQLiteBudget(root / "restored.sqlite3")
        active.initialize(limits)
        if submit(active) != InferenceStatus.COMPLETE:
            raise PilotError("fixture_reservation_failed")
        _snapshot(active.path, restored.path)
        if submit(active) != InferenceStatus.COMPLETE:
            raise PilotError("fixture_reservation_failed")
        floor = active.usage(limits)
        if restored.usage(limits).requests != 1:
            raise PilotError("fixture_restore_invalid")
        if restored.reconcile_recovery(limits, floor) != floor:
            raise PilotError("fixture_reconciliation_failed")
        if submit(restored) != InferenceStatus.BUDGET_EXHAUSTED or provider.calls != 2:
            raise PilotError("restored_budget_overrun")


def commission(scratch=None):
    result = rehearse(scratch)
    exercise_budget(scratch)
    return {**asdict(result), "budget_recovery_reconciled": True}


def main():
    parser = argparse.ArgumentParser(description="Run local synthetic commissioning checks.")
    parser.add_argument("--scratch", type=Path, help="Existing owner-only scratch directory")
    args = parser.parse_args()
    try:
        evidence = commission(args.scratch)
    except KeyboardInterrupt:
        parser.exit(130, "synthetic_commissioning_interrupted\n")
    except (PilotError, OSError, ValueError, tarfile.TarError, sqlite3.Error, subprocess.SubprocessError):
        parser.exit(1, "synthetic_commissioning_failed\n")
    print(json.dumps(evidence, sort_keys=True))


if __name__ == "__main__":
    main()
