"""Local SQLite prototype. Registry files belong in owner-only private storage."""

from contextlib import contextmanager
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from time import time
from uuid import uuid4

from private_library.contracts import (
    DiscoverySnapshot, DocumentLines, DocumentSection, Extraction, ImageRegion, IntakeOutcome, Lease, Page,
    KnowledgeUnit, RevisionState, Rights, SheetRange, Slide, SourceIdentity, StoredUnit, StructuredField, TextSpan, TimeRange,
)


REPOSITORY = Path(__file__).resolve().parents[2]
SCHEMA = Path(__file__).with_name("schema.sql")
MIGRATION_2 = Path(__file__).with_name("migration_2.sql")
SCHEMA_VERSION = 2
FAILURES = {"read_failed", "extract_failed", "revision_changed"}
LOCATION_TYPES = {
    kind.__name__: kind for kind in (
        TextSpan, Page, SheetRange, Slide, ImageRegion, TimeRange,
        DocumentSection, DocumentLines, StructuredField,
    )
}


class LeaseRejected(RuntimeError):
    """The worker no longer owns a valid and authorized claim."""


def _private_database(path, *, create=True):
    path = Path(path)
    parent = path.parent.resolve(strict=True)
    if (
        parent.is_relative_to(REPOSITORY)
        or any((item / ".git").is_file() or (item / ".git" / "HEAD").is_file()
               for item in (parent, *parent.parents))
    ):
        raise ValueError("Private registry location must be outside Git checkouts.")
    info = parent.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Private registry directory must be owner-only.")
    path = parent / path.name
    if create:
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
        or info.st_mode & 0o077 or info.st_nlink != 1
    ):
        raise PermissionError("Private registry file must be an owner-only regular file.")
    return path


def _validate_digest(digest):
    if digest is not None and (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("Malformed SHA-256 fingerprint.")


def _validate_unit(unit):
    if (not isinstance(unit.key, str) or not unit.key.strip()
            or not isinstance(unit.text, str) or not unit.text.strip()
            or unit.quality not in ("usable", "uncertain")):
        raise ValueError("Invalid knowledge unit.")
    location = unit.location
    if LOCATION_TYPES.get(type(location).__name__) is not type(location):
        raise ValueError("Unsupported location type.")
    if isinstance(location, (Page, Slide)) and location.number < 1:
        raise ValueError("Page and slide numbers start at one.")
    if isinstance(location, Slide) and location.shape < 0:
        raise ValueError("Invalid slide shape position.")
    if isinstance(location, DocumentSection) and min(location.section, location.block) < 1:
        raise ValueError("Invalid document section.")
    if isinstance(location, DocumentLines) and not 1 <= location.first <= location.last:
        raise ValueError("Invalid document line range.")
    if isinstance(location, StructuredField) and (
        not isinstance(location.path, tuple)
        or any(type(part) not in (str, int) or (isinstance(part, int) and part < 0) for part in location.path)
    ):
        raise ValueError("Invalid structured field path.")
    if isinstance(location, SheetRange) and (
        not location.sheet or not re.fullmatch(r"[A-Z]+[1-9][0-9]*(?::[A-Z]+[1-9][0-9]*)?", location.a1_range)
    ):
        raise ValueError("Invalid spreadsheet range.")
    if isinstance(location, ImageRegion) and (
        min(location.x, location.y) < 0 or min(location.width, location.height) < 1
    ):
        raise ValueError("Invalid image region.")
    if isinstance(location, TextSpan) and not 0 <= location.start < location.end:
        raise ValueError("Invalid text span.")
    if isinstance(location, TimeRange) and not 0 <= location.start_ms < location.end_ms:
        raise ValueError("Invalid media time range.")


def _decode_location(kind, encoded):
    fields = json.loads(encoded)
    if kind == "StructuredField":
        fields["path"] = tuple(fields["path"])
    return LOCATION_TYPES[kind](**fields)


class SQLiteRegistry:
    def __init__(self, path, *, scope, supported_mime_types, clock=time):
        if not scope:
            raise ValueError("A stable discovery scope is required.")
        self.clock = clock
        self.supported_mime_types = frozenset(supported_mime_types)
        self._db = sqlite3.connect(_private_database(path), isolation_level=None)
        self._db.row_factory = sqlite3.Row
        try:
            self._db.execute("PRAGMA foreign_keys = ON")
            self._db.execute("PRAGMA temp_store = MEMORY")
            self._db.execute("PRAGMA trusted_schema = OFF")
            with self._transaction():
                version = self._db.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    self._apply_schema(SCHEMA)
                    self._db.execute("INSERT INTO registry VALUES (1, ?, -1)", (scope,))
                    version = 1
                elif version not in (1, SCHEMA_VERSION):
                    raise ValueError("Unsupported private registry schema version.")
                stored_scope = self._db.execute("SELECT scope FROM registry").fetchone()[0]
                if stored_scope != scope:
                    raise ValueError("Registry belongs to a different discovery scope.")
                if version == 1:
                    self._apply_schema(MIGRATION_2)
            self.scope = scope
        except BaseException:
            self._db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self._db.close()

    @contextmanager
    def _transaction(self, *, write=True):
        self._db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            self._db.execute("ROLLBACK")
            raise

    def _apply_schema(self, path):
        # The bundled scripts contain plain DDL. execute() preserves the outer transaction.
        for statement in path.read_text(encoding="utf-8").split(";"):
            if statement.strip():
                self._db.execute(statement)

    def _event(self, revision_id, event, at=None):
        if at is None:
            at = int(self.clock())
        self._db.execute(
            "INSERT INTO events (revision_id, happened_at, event) VALUES (?, ?, ?)",
            (revision_id, at, event),
        )

    def _source(self, identity):
        return self._db.execute(
            "SELECT * FROM sources WHERE provider = ? AND file_id = ?",
            (identity.provider, identity.file_id),
        ).fetchone()

    def _revision(self, source_id, revision):
        row = self._db.execute(
            """SELECT revisions.*, sources.current_revision, sources.availability,
                      sources.provider, sources.file_id
               FROM revisions JOIN sources ON sources.id = revisions.source_id
               WHERE source_id = ? AND revision = ?""",
            (source_id, revision),
        ).fetchone()
        if row is None:
            raise KeyError("Unknown source revision.")
        return row

    def _interrupt(self, row, at):
        if row["status"] == "processing":
            self._db.execute(
                "UPDATE revisions SET status = 'failed', lease_token = NULL, lease_until = NULL WHERE id = ?",
                (row["id"],),
            )
            self._event(row["id"], "interrupted", at)

    def _observe(self, item, at):
        _validate_digest(item.exact_sha256)
        fields = (item.identity.provider, item.identity.file_id, item.revision, item.mime_type)
        if any(not isinstance(field, str) or not field.strip() for field in fields):
            raise ValueError("Incomplete source observation.")
        source = self._source(item.identity)
        if source is None:
            source_id = uuid4().hex
            self._db.execute(
                "INSERT INTO sources VALUES (?, ?, ?, 'available', ?)",
                (source_id, item.identity.provider, item.identity.file_id, item.revision),
            )
            change = "new"
        else:
            source_id = source["id"]
            previous = self._revision(source_id, source["current_revision"])
            change = "unchanged" if previous["revision"] == item.revision else "modified"
            if change == "modified":
                if self._db.execute(
                    "SELECT 1 FROM revisions WHERE source_id = ? AND revision = ?",
                    (source_id, item.revision),
                ).fetchone():
                    raise ValueError("A past source revision was presented as current.")
                self._interrupt(previous, at)
            elif (
                previous["mime_type"] != item.mime_type
                or (previous["exact_sha256"] and item.exact_sha256
                    and previous["exact_sha256"] != item.exact_sha256)
            ):
                raise ValueError("Conflicting metadata for the same provider revision.")
            self._db.execute(
                "UPDATE sources SET availability = 'available', current_revision = ? WHERE id = ?",
                (item.revision, source_id),
            )
        if change != "unchanged":
            state = "held" if item.mime_type in self.supported_mime_types else "unsupported"
            row = self._db.execute(
                """INSERT INTO revisions
                   (source_id, revision, mime_type, created_at, modified_at, exact_sha256, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (source_id, item.revision, item.mime_type, item.created_at, item.modified_at, item.exact_sha256, state),
            )
            self._event(row.lastrowid, change, at)
        else:
            state = previous["status"]
            self._db.execute(
                """UPDATE revisions
                   SET exact_sha256 = COALESCE(exact_sha256, ?),
                       created_at = COALESCE(created_at, ?), modified_at = COALESCE(modified_at, ?)
                   WHERE id = ?""",
                (item.exact_sha256, item.created_at, item.modified_at, previous["id"]),
            )
            if source["availability"] != "available":
                self._event(previous["id"], "available_again", at)
        return IntakeOutcome(source_id, item.revision, change, state)

    def _unavailable(self, source, state, at):
        revision = self._revision(source["id"], source["current_revision"])
        if source["availability"] != state:
            self._interrupt(revision, at)
            self._db.execute("UPDATE sources SET availability = ? WHERE id = ?", (state, source["id"]))
            self._event(revision["id"], state, at)
        status = self._revision(source["id"], source["current_revision"])["status"]
        return IntakeOutcome(source["id"], source["current_revision"], state, status)

    def reconcile(self, snapshot: DiscoverySnapshot):
        if (snapshot.scope != self.scope or type(snapshot.complete) is not bool
                or type(snapshot.observed_at) is not int or snapshot.observed_at < 0):
            raise ValueError("Invalid discovery scope, completeness flag, or timestamp.")
        identities = [item.identity for item in (*snapshot.observations, *snapshot.unavailable)]
        if len(identities) != len(set(identities)):
            raise ValueError("Repeated identity in discovery snapshot.")
        if any(item.state not in ("deleted", "inaccessible") for item in snapshot.unavailable):
            raise ValueError("Invalid explicit unavailability.")
        # Absence in a partial inventory conveys nothing. Missing never means deleted.
        present = set(identities)
        with self._transaction():
            last = self._db.execute("SELECT observed_at FROM registry").fetchone()[0]
            if snapshot.observed_at <= last:
                raise ValueError("Discovery snapshot is stale or out of order.")
            result = [self._observe(item, snapshot.observed_at) for item in snapshot.observations]
            for item in snapshot.unavailable:
                source = self._source(item.identity)
                if source is not None:
                    result.append(self._unavailable(source, item.state, snapshot.observed_at))
            if snapshot.complete:
                available = self._db.execute("SELECT * FROM sources WHERE availability = 'available'").fetchall()
                for source in available:
                    if SourceIdentity(source["provider"], source["file_id"]) not in present:
                        result.append(self._unavailable(source, "missing", snapshot.observed_at))
            self._db.execute("UPDATE registry SET observed_at = ?", (snapshot.observed_at,))
        return tuple(result)

    @staticmethod
    def _rights(row):
        return Rights(row["ownership"], row["sensitivity"], bool(row["processing_right"]), row["publication_right"])

    def set_rights(self, source_id, revision, rights):
        if type(rights.processing) is not bool:
            raise ValueError("Processing authorization must be explicit.")
        with self._transaction():
            row = self._revision(source_id, revision)
            status = row["status"]
            token, until = row["lease_token"], row["lease_until"]
            if status in ("held", "pending", "failed", "processing", "unsupported"):
                if row["mime_type"] not in self.supported_mime_types:
                    status = "unsupported"
                elif not rights.permits_processing:
                    status = "held"
                elif status in ("held", "unsupported"):
                    status = "pending"
                if status != "processing":
                    token, until = None, None
            if self._rights(row) == rights and row["status"] == status:
                return
            self._db.execute(
                """UPDATE revisions SET ownership = ?, sensitivity = ?, processing_right = ?, publication_right = ?,
                   status = ?, lease_token = ?, lease_until = ? WHERE id = ?""",
                (rights.ownership, rights.sensitivity, rights.processing, rights.publication,
                 status, token, until, row["id"]),
            )
            self._event(row["id"], "rights_changed")

    def _duplicate(self, row, digest):
        if digest is None:
            return None
        return self._db.execute(
            """SELECT revisions.id FROM revisions JOIN sources ON sources.id = source_id
               WHERE exact_sha256 = ? AND mime_type = ? AND revisions.id != ?
                 AND status = 'completed' AND availability = 'available'
                 AND processing_right = 1 AND ownership IN ('owned', 'licensed', 'authorized')
                 AND sensitivity IN ('public', 'internal')
               ORDER BY revisions.id LIMIT 1""",
            (digest, row["mime_type"], row["id"]),
        ).fetchone()

    def _record_duplicate(self, row, canonical, digest, now, *, extractor_version=None):
        self._db.execute(
            """UPDATE revisions SET status = 'duplicate', duplicate_of = ?, exact_sha256 = ?,
               extractor_version = ?, lease_token = NULL, lease_until = NULL WHERE id = ?""",
            (canonical["id"], digest, extractor_version, row["id"]),
        )
        self._event(row["id"], "duplicate", now)

    def claim(self, source_id, *, lease_seconds=300, retry_failed=False, expected_revision=None, deadline=None):
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
            raise ValueError("Invalid lease duration.")
        with self._transaction():
            source = self._db.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
            if source is None or source["availability"] != "available":
                return None
            if expected_revision is not None and source["current_revision"] != expected_revision:
                return None
            row = self._revision(source_id, source["current_revision"])
            now = int(self.clock())
            if deadline is not None and now >= deadline:
                return None
            if not self._rights(row).permits_processing or row["mime_type"] not in self.supported_mime_types:
                return None
            expired = row["status"] == "processing" and row["lease_until"] <= now
            if not (expired or row["status"] == "pending" or (retry_failed and row["status"] == "failed")):
                return None
            if expired:
                self._interrupt(row, now)
            duplicate = self._duplicate(row, row["exact_sha256"])
            if duplicate is not None:
                self._record_duplicate(row, duplicate, row["exact_sha256"], now)
                return None
            token = uuid4().hex
            until = now + lease_seconds if deadline is None else min(deadline, now + lease_seconds)
            self._db.execute(
                """UPDATE revisions SET status = 'processing', lease_token = ?, lease_until = ?
                   WHERE id = ?""",
                (token, until, row["id"]),
            )
            self._event(row["id"], "claimed", now)
            return Lease(source_id, SourceIdentity(source["provider"], source["file_id"]),
                         row["revision"], token, until)

    def _claimed(self, lease, now):
        row = self._revision(lease.source_id, lease.revision)
        if (
            row["current_revision"] != lease.revision or row["availability"] != "available"
            or row["status"] != "processing" or row["lease_token"] != lease.token
            or row["lease_until"] <= now or not self._rights(row).permits_processing
            or row["mime_type"] not in self.supported_mime_types
            or SourceIdentity(row["provider"], row["file_id"]) != lease.identity
        ):
            raise LeaseRejected("Processing lease is no longer valid.")
        return row

    def assert_active_lease(self, lease: Lease):
        """Recheck exact revision, processing rights, and lease before a private read."""
        with self._transaction(write=False):
            self._claimed(lease, int(self.clock()))

    def complete(self, lease: Lease, extraction: Extraction):
        if (lease.identity, lease.revision) != (extraction.identity, extraction.revision):
            raise LeaseRejected("Extraction refers to a different provider revision.")
        _validate_digest(extraction.exact_sha256)
        if not extraction.extractor_version or not extraction.units:
            raise ValueError("Extraction must include versioned knowledge units.")
        for unit in extraction.units:
            _validate_unit(unit)
        with self._transaction():
            now = int(self.clock())
            row = self._claimed(lease, now)
            if row["exact_sha256"] and extraction.exact_sha256 and row["exact_sha256"] != extraction.exact_sha256:
                raise ValueError("Extraction fingerprint conflicts with discovery.")
            digest = extraction.exact_sha256 or row["exact_sha256"]
            duplicate = self._duplicate(row, digest)
            if duplicate is not None:
                self._record_duplicate(row, duplicate, digest, now, extractor_version=extraction.extractor_version)
                return "duplicate"
            self._db.executemany(
                """INSERT INTO units (revision_id, unit_key, content, location_kind, location_json, quality)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                ((row["id"], unit.key, unit.text, type(unit.location).__name__,
                  json.dumps(asdict(unit.location), sort_keys=True), unit.quality)
                 for unit in extraction.units),
            )
            self._db.execute(
                """UPDATE revisions SET status = 'completed', exact_sha256 = ?, extractor_version = ?,
                   lease_token = NULL, lease_until = NULL WHERE id = ?""",
                (digest, extraction.extractor_version, row["id"]),
            )
            self._event(row["id"], "completed", now)
            return "completed"

    def fail(self, lease, reason):
        if reason not in FAILURES:
            raise ValueError("Invalid failure code.")
        with self._transaction():
            now = int(self.clock())
            row = self._claimed(lease, now)
            self._db.execute(
                "UPDATE revisions SET status = 'failed', lease_token = NULL, lease_until = NULL WHERE id = ?",
                (row["id"],),
            )
            self._event(row["id"], reason, now)

    def get_revision(self, source_id, revision):
        row = self._revision(source_id, revision)
        canonical = None
        if row["duplicate_of"] is not None:
            canonical = tuple(self._db.execute(
                "SELECT source_id, revision FROM revisions WHERE id = ?", (row["duplicate_of"],)
            ).fetchone())
        return RevisionState(
            SourceIdentity(row["provider"], row["file_id"]), row["revision"], row["mime_type"],
            row["created_at"], row["modified_at"], row["exact_sha256"], row["availability"],
            row["current_revision"] == revision, row["status"], self._rights(row),
            canonical, row["extractor_version"],
        )

    def read_units(self, source_id, revision):
        """Read directly held units without following duplicate links or granting rights."""
        # A single SQLite read snapshot keeps the rights check and read consistent.
        with self._transaction(write=False):
            row = self._revision(source_id, revision)
            if row["availability"] != "available" or not self._rights(row).permits_processing:
                raise PermissionError("Knowledge access is not authorized.")
            return tuple(
                StoredUnit(
                    KnowledgeUnit(
                        unit["unit_key"], unit["content"],
                        _decode_location(unit["location_kind"], unit["location_json"]),
                        unit["quality"],
                    ),
                    unit["classification_status"], unit["taxonomy_version"],
                )
                for unit in self._db.execute(
                    "SELECT * FROM units WHERE revision_id = ? ORDER BY rowid", (row["id"],)
                )
            )

    def history(self, source_id, revision):
        """Return event codes and times to an authorized private caller."""
        row = self._revision(source_id, revision)
        return tuple(
            (event["happened_at"], event["event"]) for event in self._db.execute(
                "SELECT happened_at, event FROM events WHERE revision_id = ? ORDER BY id", (row["id"],)
            )
        )
