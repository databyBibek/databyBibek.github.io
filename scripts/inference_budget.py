"""Durable conservative reservation ledger for one approved synthetic budget."""

from contextlib import closing
from dataclasses import astuple
import json
from pathlib import Path
import sqlite3

from inference_broker import InferenceUsage, reserve_usage
from private_library.sqlite_registry import _private_database


class SQLiteBudget:
    def __init__(self, path):
        self.path = Path(path)

    def initialize(self, limits):
        """Explicit synthetic commissioning. Runtime never provisions a missing quota."""
        connection, _ = self._open(limits, initialize=True)
        with closing(connection) as db, db:
            pass

    def _open(self, limits, *, initialize=False):
        if not initialize and not self.path.is_file():
            raise ValueError("budget_missing")
        path = _private_database(self.path, create=initialize)
        db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=2)
        try:
            db.execute("PRAGMA trusted_schema = OFF")
            db.execute("PRAGMA synchronous = FULL")
            db.execute("BEGIN IMMEDIATE")
            policy = json.dumps(astuple(limits), separators=(",", ":"))
            if initialize:
                db.execute("""CREATE TABLE IF NOT EXISTS inference_budget(
                id INTEGER PRIMARY KEY CHECK (id = 1),
                policy TEXT NOT NULL,
                requests INTEGER NOT NULL CHECK (requests >= 0),
                output INTEGER NOT NULL CHECK (output >= 0),
                cost INTEGER NOT NULL CHECK (cost >= 0)
            )""")
                db.execute("INSERT OR IGNORE INTO inference_budget VALUES (1, ?, 0, 0, 0)", (policy,))
            row = db.execute(
                "SELECT policy, requests, output, cost FROM inference_budget WHERE id = 1"
            ).fetchone()
            if row is None or row[0] != policy or any(type(value) is not int or value < 0 for value in row[1:]):
                raise ValueError("budget_policy_unavailable")
            return db, InferenceUsage(*row[1:])
        except BaseException:
            db.close()
            raise

    def reserve(self, limits, output, cost):
        connection, usage = self._open(limits)
        with closing(connection) as db, db:
            updated = reserve_usage(limits, usage, output, cost)
            if updated is None:
                return False
            db.execute("UPDATE inference_budget SET requests = ?, output = ?, cost = ? WHERE id = 1",
                       astuple(updated))
        # Adapter code only runs after the reservation commit succeeds.
        return True

    def usage(self, limits):
        connection, usage = self._open(limits)
        with closing(connection) as db, db:
            return usage

    def reconcile_recovery(self, limits, trusted_usage):
        """Raise restored counters to an independently trusted conservative floor.

        Call only while inference workers are stopped. The caller must obtain the
        floor outside the restored backup; this method cannot authenticate it.
        If no trustworthy floor exists, keep inference disabled.
        """
        if type(trusted_usage) is not InferenceUsage or any(
            type(value) is not int or value < 0 for value in astuple(trusted_usage)
        ):
            raise ValueError("trusted_usage_required")
        connection, usage = self._open(limits)
        with closing(connection) as db, db:
            updated = InferenceUsage(*(max(a, b) for a, b in zip(astuple(usage), astuple(trusted_usage))))
            db.execute("UPDATE inference_budget SET requests = ?, output = ?, cost = ? WHERE id = 1",
                       astuple(updated))
        return updated
