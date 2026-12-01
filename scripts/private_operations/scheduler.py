"""Opt-in durable offline scheduling for the existing synthetic intake worker."""

from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
from dataclasses import dataclass, field
from uuid import uuid4

from private_library.sqlite_registry import LeaseRejected, _private_database
from private_operations.intake import ATTEMPT_EVENTS, PROVIDER, Policy, SyntheticOperationsRegistry, _process


@dataclass(frozen=True)
class TaskLease:
    task_id: str
    source_id: str = field(repr=False)
    revision: str = field(repr=False)
    token: str = field(repr=False)
    expires_at: int
    attempts: int


class OfflineScheduler(SyntheticOperationsRegistry):
    """Store exact-revision tasks beside the authoritative revision registry."""

    def __init__(self, path, *, supported_mime_types, clock, policy=Policy(), capacity=1000):
        if type(capacity) is not int or not 1 <= capacity <= 10_000:
            raise ValueError("invalid_queue_capacity")
        self.capacity = capacity
        self.policy = policy
        super().__init__(path, supported_mime_types=supported_mime_types, clock=clock)
        try:
            with self._transaction():
                self._db.execute("""CREATE TABLE IF NOT EXISTS offline_tasks (
                    id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    revision TEXT NOT NULL,
                    due_at INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN (
                        'queued', 'leased', 'completed', 'duplicate', 'held', 'fenced', 'retry_exhausted'
                    )),
                    attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts >= 0),
                    token TEXT,
                    expires_at INTEGER,
                    outcome TEXT,
                    CHECK((status = 'leased') = (token IS NOT NULL AND expires_at IS NOT NULL)),
                    UNIQUE(source_id, revision),
                    FOREIGN KEY(source_id, revision) REFERENCES revisions(source_id, revision)
                )""")
                self._db.execute("""CREATE TABLE IF NOT EXISTS offline_task_events (
                    sequence INTEGER PRIMARY KEY,
                    task_id TEXT NOT NULL REFERENCES offline_tasks(id),
                    happened_at INTEGER NOT NULL,
                    event TEXT NOT NULL
                )""")
                self._db.execute("""CREATE INDEX IF NOT EXISTS offline_tasks_due
                    ON offline_tasks(status, due_at, expires_at)""")
        except BaseException:
            self.close()
            raise

    def _audit(self, task_id, event):
        self._db.execute(
            "INSERT INTO offline_task_events(task_id, happened_at, event) VALUES (?, ?, ?)",
            (task_id, int(self.clock()), event),
        )

    def enqueue(self, source_id, revision, *, due_at):
        if type(due_at) is not int or not 0 <= due_at < 2**63:
            raise ValueError("invalid_due_time")
        with self._transaction():
            row = self._revision(source_id, revision)
            if row["provider"] != PROVIDER or row["current_revision"] != revision:
                raise ValueError("synthetic_current_revision_required")
            previous = self._db.execute(
                "SELECT id FROM offline_tasks WHERE source_id = ? AND revision = ?", (source_id, revision),
            ).fetchone()
            if previous is not None:
                return previous["id"]
            if self._db.execute("SELECT count(*) FROM offline_tasks").fetchone()[0] >= self.capacity:
                raise ValueError("offline_queue_capacity")
            task_id = uuid4().hex
            self._db.execute(
                """INSERT INTO offline_tasks(id, source_id, revision, due_at, status)
                   VALUES (?, ?, ?, ?, 'queued')""", (task_id, source_id, revision, due_at),
            )
            self._audit(task_id, "queued")
            return task_id

    def claim_due(self):
        with self._transaction():
            now = int(self.clock())
            row = self._db.execute("""
                SELECT * FROM offline_tasks WHERE (status = 'queued' AND due_at <= ?)
                OR (status = 'leased' AND expires_at <= ?)
                ORDER BY due_at, id LIMIT 1
            """, (now, now)).fetchone()
            if row is None:
                return None
            if row["status"] == "leased":
                self._audit(row["id"], "lease_expired")
            token = uuid4().hex
            expires = now + self.policy.lease_seconds
            attempts = row["attempts"] + 1
            self._db.execute(
                """UPDATE offline_tasks SET status = 'leased', token = ?, expires_at = ?, attempts = ?
                   WHERE id = ?""", (token, expires, attempts, row["id"]),
            )
            self._audit(row["id"], "claimed")
            return TaskLease(row["id"], row["source_id"], row["revision"], token, expires, attempts)

    def _finish(self, task, outcome, *, retry_at=None):
        with self._transaction():
            now = int(self.clock())
            status = "queued" if retry_at is not None else outcome
            changed = self._db.execute("""
                UPDATE offline_tasks SET status = ?, outcome = ?, due_at = coalesce(?, due_at),
                    expires_at = NULL, token = NULL
                WHERE id = ? AND status = 'leased' AND token = ? AND expires_at > ?
            """, (status, outcome, retry_at, task.task_id, task.token, now)).rowcount
            if changed != 1:
                return "stale_task"
            self._audit(task.task_id, outcome)
            return outcome

    def _run_task(self, task, extract):
        state = self.get_revision(task.source_id, task.revision)
        if not state.current or state.availability != "available":
            return self._finish(task, "fenced")
        if not state.rights.permits_processing or state.mime_type not in self.supported_mime_types:
            return self._finish(task, "held")
        if state.status in ("completed", "duplicate"):
            return self._finish(task, state.status)
        events = [(at, event) for at, event in self.history(task.source_id, task.revision)
                  if event in ATTEMPT_EVENTS]
        if events and events[-1][1] in ("extract_failed", "revision_changed"):
            return self._finish(task, "held")
        attempts = sum(event == "claimed" for _, event in events)
        if attempts >= self.policy.max_attempts or task.attempts > self.policy.max_attempts:
            return self._finish(task, "retry_exhausted")
        now = int(self.clock())
        if events and events[-1][1] == "read_failed":
            due_at = events[-1][0] + self.policy.delay(attempts)
            if now < due_at:
                return self._finish(task, "retry_deferred", retry_at=due_at)

        lease = self.claim(task.source_id, lease_seconds=self.policy.lease_seconds,
                           retry_failed=state.status == "failed", expected_revision=task.revision,
                           deadline=task.expires_at)
        if lease is None:
            current = self.get_revision(task.source_id, task.revision)
            if current.status == "duplicate" and current.current and current.rights.permits_processing:
                return self._finish(task, "duplicate")
            if current.current and current.rights.permits_processing and current.status == "processing":
                return self._finish(task, "worker_busy", retry_at=now + self.policy.lease_seconds)
            return self._finish(task, "fenced")
        counts = Counter()
        try:
            self.assert_active_lease(lease)
        except LeaseRejected:
            return self._finish(task, "fenced")
        _process(self, lease, extract, self.policy, counts)
        for outcome in ("completed", "duplicate", "fenced"):
            if counts[outcome]:
                return self._finish(task, outcome)
        if counts["transient_failure"]:
            if attempts + 1 >= self.policy.max_attempts or task.attempts >= self.policy.max_attempts:
                return self._finish(task, "retry_exhausted")
            at, _ = self.history(task.source_id, task.revision)[-1]
            return self._finish(task, "retry_deferred", retry_at=at + self.policy.delay(attempts + 1))
        return self._finish(task, "held")

    def run_due(self, extract):
        """Run one bounded batch. Interruptions leave leases for recovery."""
        outcomes = Counter()
        for _ in range(self.policy.max_jobs):
            task = self.claim_due()
            if task is None:
                break
            outcomes[self._run_task(task, extract)] += 1
        return dict(outcomes)

    def queue_snapshot(self):
        with self._transaction(write=False):
            return _snapshot(self._db)


def _snapshot(db):
    counts = dict(db.execute("SELECT status, count(*) FROM offline_tasks GROUP BY status"))
    tasks = [dict(row) for row in db.execute("""
        SELECT id AS task_id, status, due_at, expires_at, attempts, outcome
        FROM offline_tasks ORDER BY due_at, id LIMIT 25
    """)]
    events = [dict(row) for row in db.execute("""
        SELECT task_id, happened_at, event FROM offline_task_events ORDER BY sequence DESC LIMIT 25
    """)]
    return {"counts": counts, "tasks": tasks, "events": events}


def read_queue_snapshot(path: Path):
    """Open the initialized queue read-only without exposing source IDs, revisions, or tokens."""
    private = _private_database(path, create=False)
    with closing(sqlite3.connect(private.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("BEGIN")
        return _snapshot(db)
