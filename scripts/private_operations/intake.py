"""Offline Phase I trial using synthetic inventory, processing, and fault injection."""

from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import fcntl
import json
from pathlib import Path
import sqlite3
from typing import Callable, Literal

from private_library.contracts import DiscoverySnapshot, Extraction, Lease, Observation, SourceIdentity, Unavailable
from private_library.enrichment_registry import EnrichmentRegistry
from private_library.sqlite_registry import LeaseRejected, _private_database

SCOPE = "synthetic-phase-i"
PROVIDER = "synthetic-phase-i"
RUN_STATES = frozenset({"ran", "not_due", "busy", "invalid_snapshot", "storage_error"})
ATTEMPT_EVENTS = {"claimed", "read_failed", "extract_failed", "revision_changed", "interrupted"}


@dataclass(frozen=True)
class Policy:
    cadence_seconds: int = 60
    freshness_seconds: int = 120
    lease_seconds: int = 300
    max_attempts: int = 3
    retry_base_seconds: int = 60
    retry_cap_seconds: int = 900
    max_jobs: int = 20
    max_observations: int = 500
    max_units_per_job: int = 1000
    max_text_bytes_per_job: int = 1_000_000

    def __post_init__(self):
        limits = {
            "cadence_seconds": (1, 86_400),
            "freshness_seconds": (1, 86_400),
            "lease_seconds": (1, 3600),
            "max_attempts": (1, 10),
            "retry_base_seconds": (1, 86_400),
            "retry_cap_seconds": (self.retry_base_seconds, 86_400),
            "max_jobs": (1, 500),
            "max_observations": (1, 10_000),
            "max_units_per_job": (1, 10_000),
            "max_text_bytes_per_job": (1, 10_000_000),
        }
        if any(type(value) is not int or not limits[key][0] <= value <= limits[key][1]
               for key, value in asdict(self).items()):
            raise ValueError("Invalid synthetic intake policy.")

    def delay(self, attempts):
        return min(self.retry_cap_seconds, self.retry_base_seconds * 2 ** max(0, attempts - 1))


@dataclass(frozen=True)
class Report:
    status: Literal["ran", "not_due", "busy", "invalid_snapshot", "storage_error"]
    observations: int = 0
    missing: int = 0
    deleted: int = 0
    inaccessible: int = 0
    held: int = 0
    already_complete: int = 0
    duplicate: int = 0
    completed: int = 0
    recovered: int = 0
    running: int = 0
    retry_deferred: int = 0
    retry_exhausted: int = 0
    transient_failure: int = 0
    permanent_failure: int = 0
    fenced: int = 0
    job_limit: int = 0

    def to_json(self):
        """Serialize an allowlist of status codes and nonnegative aggregate counts."""
        fields = asdict(self)
        if fields.pop("status") not in RUN_STATES or any(
            type(value) is not int or value < 0 for value in fields.values()
        ):
            raise ValueError("Invalid aggregate report.")
        return json.dumps(asdict(self), sort_keys=True)


class RetryableSyntheticRead(Exception):
    """A simulated transient read failure. The exception text is never reported."""


class SyntheticOperationsRegistry(EnrichmentRegistry):
    """Restrict the trial to a named synthetic registry and use its existing durable state."""

    def __init__(self, path, *, supported_mime_types, clock):
        path = Path(path)
        self._operations_lock = path.with_name(path.name + ".phase-i.lock")
        super().__init__(path, scope=SCOPE, supported_mime_types=supported_mime_types, clock=clock)

    def _last_inventory(self):
        return self._db.execute("SELECT observed_at FROM registry WHERE singleton = 1").fetchone()[0]

    @contextmanager
    def _batch_lock(self):
        path = _private_database(self._operations_lock)
        with path.open("rb") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            try:
                yield True
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def _eligible(registry, item, policy, counts):
    revision = registry.get_revision(item.source_id, item.revision)
    if revision.identity.provider != PROVIDER or not revision.current or revision.availability != "available":
        counts["fenced"] += 1
        return None
    if not revision.rights.permits_processing or revision.mime_type not in registry.supported_mime_types:
        counts["held"] += 1
        return None
    if revision.status in ("completed", "duplicate"):
        counts["already_complete" if revision.status == "completed" else "duplicate"] += 1
        return None

    events = [(at, name) for at, name in registry.history(item.source_id, item.revision) if name in ATTEMPT_EVENTS]
    attempts = sum(name == "claimed" for _, name in events)
    previous = events[-1][1] if events else None
    if (revision.status not in ("pending", "processing", "failed")
            or previous in ("extract_failed", "revision_changed")
            or (revision.status == "failed" and previous not in ("read_failed", "interrupted"))):
        counts["held"] += 1
        return None
    if attempts >= policy.max_attempts:
        # Expiry fences late completions even when no new lease is issued.
        counts["retry_exhausted"] += 1
        return None
    if previous == "read_failed":
        if int(registry.clock()) < events[-1][0] + policy.delay(attempts):
            counts["retry_deferred"] += 1
            return None
    return revision.status


def _fail(registry, lease, reason, counts):
    try:
        registry.fail(lease, reason)
    except LeaseRejected:
        counts["fenced"] += 1
    else:
        counts["transient_failure" if reason == "read_failed" else "permanent_failure"] += 1


def _process(registry, lease, extract, policy, counts):
    try:
        result = extract(lease)
        if not isinstance(result, Extraction):
            raise ValueError("Invalid synthetic result.")
        if (len(result.units) > policy.max_units_per_job
                or sum(len(unit.text.encode("utf-8")) for unit in result.units) > policy.max_text_bytes_per_job):
            raise ValueError("Synthetic result exceeds limits.")
    except RetryableSyntheticRead:
        _fail(registry, lease, "read_failed", counts)
        return
    except Exception:
        _fail(registry, lease, "extract_failed", counts)
        return
    try:
        counts[registry.complete(lease, result)] += 1
    except LeaseRejected:
        # A mismatched rendition may leave the current lease valid. Mark that lease
        # failed when possible. A revoked or expired lease cannot record failure.
        try:
            registry.fail(lease, "revision_changed")
        except LeaseRejected:
            pass
        counts["fenced"] += 1
    except (TypeError, ValueError, sqlite3.IntegrityError):
        _fail(registry, lease, "extract_failed", counts)


def _run(registry, snapshot, extract, policy, counts):
    now = int(registry.clock())
    if (not isinstance(snapshot, DiscoverySnapshot) or snapshot.scope != SCOPE
            or type(snapshot.observed_at) is not int or not 0 <= snapshot.observed_at <= now
            or snapshot.observed_at < now - policy.freshness_seconds
            or not isinstance(snapshot.observations, tuple) or not isinstance(snapshot.unavailable, tuple)):
        return "invalid_snapshot"
    total = len(snapshot.observations) + len(snapshot.unavailable)
    if total > policy.max_observations or any(
        not isinstance(item, Observation) or not isinstance(item.identity, SourceIdentity)
        or item.identity.provider != PROVIDER
        for item in snapshot.observations
    ) or any(
        not isinstance(item, Unavailable) or not isinstance(item.identity, SourceIdentity)
        or item.identity.provider != PROVIDER
        for item in snapshot.unavailable
    ):
        return "invalid_snapshot"
    last = registry._last_inventory()
    if last >= 0 and snapshot.observed_at < last + policy.cadence_seconds:
        return "not_due"
    try:
        outcomes = registry.reconcile(snapshot)
    except ValueError:
        return "invalid_snapshot"

    counts["observations"] = len(snapshot.observations)
    # Preexisting pending work takes priority. Preserve inventory order within each group.
    candidates = sorted(outcomes, key=lambda item: item.change != "unchanged")
    claims = 0
    for item in candidates:
        if item.change in ("missing", "deleted", "inaccessible"):
            counts[item.change] += 1
            continue
        status = _eligible(registry, item, policy, counts)
        if status is None:
            continue
        if claims >= policy.max_jobs:
            counts["job_limit"] += 1
            continue
        claims += 1
        lease = registry.claim(item.source_id, lease_seconds=policy.lease_seconds, retry_failed=status == "failed",
                               expected_revision=item.revision)
        if lease is None:
            state = registry.get_revision(item.source_id, item.revision)
            if state.status == "duplicate":
                counts["duplicate"] += 1
            elif state.current and state.status == "processing":
                counts["running"] += 1
            else:
                counts["fenced"] += 1
            continue
        if lease.revision != item.revision or lease.identity.provider != PROVIDER:
            try:
                registry.fail(lease, "revision_changed")
            except LeaseRejected:
                pass
            counts["fenced"] += 1
            continue
        if status == "processing":
            counts["recovered"] += 1
        _process(registry, lease, extract, policy, counts)
    return "ran"


def run_synthetic_tick(
    registry: SyntheticOperationsRegistry,
    snapshot: DiscoverySnapshot,
    extract: Callable[[Lease], Extraction],
    *,
    policy: Policy = Policy(),
) -> Report:
    """Run one explicit tick for trusted synthetic fixtures without a scheduler or live adapter."""
    if not isinstance(registry, SyntheticOperationsRegistry):
        raise TypeError("A synthetic operations registry is required.")
    counts = Counter()
    try:
        with registry._batch_lock() as locked:
            status = _run(registry, snapshot, extract, policy, counts) if locked else "busy"
    except (OSError, sqlite3.Error):
        status = "storage_error"
    return Report(status, **counts)
