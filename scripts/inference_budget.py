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

    def _open(self, limits):
        db = sqlite3.connect(_private_database(self.path), timeout=2)
        try:
            db.execute("PRAGMA trusted_schema = OFF")
            db.execute("PRAGMA synchronous = FULL")
            db.execute("BEGIN IMMEDIATE")
            policy = json.dumps(astuple(limits), separators=(",", ":"))
            db.execute("""CREATE TABLE IF NOT EXISTS inference_budget(
                id INTEGER PRIMARY KEY CHECK (id = 1),
                policy TEXT NOT NULL,
                requests INTEGER NOT NULL CHECK (requests >= 0),
                output INTEGER NOT NULL CHECK (output >= 0),
                cost INTEGER NOT NULL CHECK (cost >= 0)
            )""")
            db.execute("INSERT OR IGNORE INTO inference_budget VALUES (1, ?, 0, 0, 0)", (policy,))
            saved, *values = db.execute(
                "SELECT policy, requests, output, cost FROM inference_budget WHERE id = 1"
            ).fetchone()
            if saved != policy or any(type(value) is not int or value < 0 for value in values):
                raise ValueError("budget_policy_unavailable")
            return db, InferenceUsage(*values)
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
