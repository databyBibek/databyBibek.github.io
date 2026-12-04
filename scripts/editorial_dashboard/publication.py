"""Owner-initiated local release rehearsal. Contains no public destination adapter."""

from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
import json
import sqlite3

from editorial_dashboard.review import digest
from editorial_dashboard.storage import connect
from publication_rehearsal import ReleaseRejected, Snapshot, rehearse
from release_validation.gate import ReleaseApproval, ReleaseCandidate


@dataclass(frozen=True)
class OwnerAction:
    draft_id: int
    draft_revision: int
    candidate_digest: str
    expected_public_revision: str | None
    session_credential: str = field(repr=False)
    confirm_publication: bool = False
    restore_revision: str | None = None



def _package_bytes(title, canonical_path, body):
    # JSON string literals are YAML-compatible and keep metadata within one line.
    return (
        "---\nlayout: post\n"
        f"title: {json.dumps(title, ensure_ascii=True)}\n"
        f"permalink: {json.dumps(canonical_path)}\n"
        f"---\n\n{body}\n"
    ).encode("utf-8")


def _release_package(db, snapshot):
    markdown = _package_bytes(snapshot.title, snapshot.canonical_path, snapshot.body)
    db.execute("""CREATE TABLE IF NOT EXISTS editorial_release_packages (
        revision_id TEXT PRIMARY KEY REFERENCES editorial_release_rehearsals(revision_id),
        checksum TEXT NOT NULL,
        markdown BLOB NOT NULL
    )""")
    db.execute(
        "INSERT OR IGNORE INTO editorial_release_packages VALUES (?, ?, ?)",
        (snapshot.revision_id, sha256(markdown).hexdigest(), markdown),
    )

def _verified_package(db, revision_id, title, path, body):
    package = db.execute(
        "SELECT markdown, checksum FROM editorial_release_packages WHERE revision_id = ?", (revision_id,),
    ).fetchone()
    expected = _package_bytes(title, path, body)
    if package is None or package["markdown"] != expected or package["checksum"] != sha256(expected).hexdigest():
        raise ReleaseRejected("release_package_unavailable")
    return package["checksum"]


def _preview_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS editorial_preview_destinations (
        canonical_path TEXT PRIMARY KEY,
        revision_id TEXT NOT NULL REFERENCES editorial_release_packages(revision_id)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS editorial_preview_journal (
        sequence INTEGER PRIMARY KEY,
        canonical_path TEXT NOT NULL,
        revision_id TEXT NOT NULL REFERENCES editorial_release_packages(revision_id),
        action TEXT NOT NULL CHECK(action IN ('synchronized', 'restored')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")


def _synchronize_preview(db, snapshot):
    """Apply the staged revision to an isolated SQLite destination."""
    _preview_tables(db)
    _verified_package(db, snapshot.revision_id, snapshot.title, snapshot.canonical_path, snapshot.body)
    current = db.execute(
        "SELECT revision_id FROM editorial_preview_destinations WHERE canonical_path = ?",
        (snapshot.canonical_path,),
    ).fetchone()
    revision = current["revision_id"] if current else None
    if revision != snapshot.revision_id:
        if revision != snapshot.previous_revision:
            raise ReleaseRejected("preview_destination_stale")
        db.execute("""
            INSERT INTO editorial_preview_destinations (canonical_path, revision_id) VALUES (?, ?)
            ON CONFLICT(canonical_path) DO UPDATE SET revision_id = excluded.revision_id
        """, (snapshot.canonical_path, snapshot.revision_id))
    db.execute("""
        INSERT INTO editorial_preview_journal(canonical_path, revision_id, action)
        SELECT ?, ?, 'synchronized' WHERE NOT EXISTS (
            SELECT 1 FROM editorial_preview_journal WHERE revision_id = ? AND action = 'synchronized'
        )
    """, (snapshot.canonical_path, snapshot.revision_id, snapshot.revision_id))


def recover_preview_destination(path, expected_revision, *, credential, confirmed, authenticate_owner):
    """Repair a missing local preview pointer from an exact, prior synchronization."""
    if confirmed is not True:
        raise ReleaseRejected("explicit_owner_action_required")
    owner = authenticate_owner(credential) if credential else None
    if not owner:
        raise ReleaseRejected("owner_authentication_required")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        available = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'editorial_preview_journal'"
        ).fetchone()
        if available is None:
            raise ReleaseRejected("preview_history_unavailable")
        release = db.execute("""
            SELECT j.revision_id, r.canonical_path, r.title, r.body
            FROM editorial_preview_journal AS j
            JOIN editorial_release_rehearsals AS r ON r.revision_id = j.revision_id
            WHERE j.canonical_path = ? AND j.action = 'synchronized'
            ORDER BY j.sequence DESC LIMIT 1
        """, (path,)).fetchone()
        if release is None or release["revision_id"] != expected_revision or release["canonical_path"] != path:
            raise ReleaseRejected("preview_history_unavailable")
        _verified_package(db, expected_revision, release["title"], path, release["body"])
        current = db.execute("SELECT revision_id FROM editorial_preview_destinations WHERE canonical_path = ?",
                             (path,)).fetchone()
        if current is not None and current["revision_id"] != expected_revision:
            raise ReleaseRejected("preview_destination_stale")
        if current is None:
            db.execute("INSERT INTO editorial_preview_destinations VALUES (?, ?)", (path, expected_revision))
            db.execute("""INSERT INTO editorial_preview_journal(canonical_path, revision_id, action)
                          VALUES (?, ?, 'restored')""", (path, expected_revision))
        if authenticate_owner(credential) != owner:
            raise ReleaseRejected("owner_authentication_required")
        return current is None


def stage_owner_release(
    action: OwnerAction,
    candidate: ReleaseCandidate,
    *,
    authenticate_owner: Callable[[str], str | None],
    synchronize_preview: bool = False,
) -> Snapshot:
    """Record an explicit, revision-bound owner action in the private database.

    A trusted caller supplies the owner-session verifier and independently reviewed
    release candidate. Background workers have no authority to call this boundary.
    """
    if action.confirm_publication is not True or not action.session_credential:
        raise ReleaseRejected("explicit_owner_action_required")
    owner = authenticate_owner(action.session_credential)
    if not owner:
        raise ReleaseRejected("owner_authentication_required")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        draft = db.execute("SELECT * FROM drafts WHERE id = ?", (action.draft_id,)).fetchone()
        if draft is None or draft["revision"] != action.draft_revision:
            raise ReleaseRejected("draft_revision_mismatch")
        review = db.execute(
            "SELECT content_digest FROM editorial_reviews WHERE draft_id = ? AND revision = ? AND state = 'approved'",
            (action.draft_id, action.draft_revision),
        ).fetchone()
        if review is None or review["content_digest"] != digest(draft):
            raise ReleaseRejected("editorial_review_required")
        if (candidate.title, candidate.body) != (draft["title"], draft["content"]):
            raise ReleaseRejected("candidate_content_mismatch")

        db.execute("""
            CREATE TABLE IF NOT EXISTS editorial_release_rehearsals (
                revision_id TEXT PRIMARY KEY,
                article_id TEXT NOT NULL,
                canonical_path TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                previous_revision TEXT,
                restores_revision TEXT,
                owner_id TEXT NOT NULL,
                draft_revision INTEGER NOT NULL,
                candidate_digest TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        rows = db.execute("""
            SELECT revision_id, article_id, canonical_path, title, body,
                   previous_revision, restores_revision
            FROM editorial_release_rehearsals
            WHERE article_id = ? OR canonical_path = ?
            ORDER BY rowid
        """, (f"draft-{action.draft_id}", candidate.canonical_path))
        history = tuple(Snapshot(**dict(row)) for row in rows)
        approval = ReleaseApproval(action.candidate_digest, owner, True)
        result = rehearse(history, f"draft-{action.draft_id}", candidate, approval,
                          expected_revision=action.expected_public_revision,
                          restore_revision=action.restore_revision)
        snapshot = result[-1]
        if result is not history:
            db.execute("""
                INSERT INTO editorial_release_rehearsals (
                    revision_id, article_id, canonical_path, title, body, previous_revision,
                    restores_revision, owner_id, draft_revision, candidate_digest
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (snapshot.revision_id, snapshot.article_id, snapshot.canonical_path,
                  snapshot.title, snapshot.body, snapshot.previous_revision, snapshot.restores_revision,
                  owner, action.draft_revision, action.candidate_digest))
        _release_package(db, snapshot)
        if synchronize_preview is True:
            _synchronize_preview(db, snapshot)
        if authenticate_owner(action.session_credential) != owner:
            raise ReleaseRejected("owner_authentication_required")
        return snapshot


@dataclass(frozen=True)
class StagedIndexEntry:
    title: str
    canonical_path: str
    package_checksum: str


def staged_content_index() -> tuple[StagedIndexEntry, ...]:
    """Read a consistent, content-minimized index of the latest staged releases."""
    with connect() as db:
        db.execute("BEGIN")
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'editorial_release_rehearsals'",
        ).fetchone() is None:
            return ()
        try:
            rows = db.execute("""
                SELECT release.title, release.canonical_path, release.body, package.checksum, package.markdown
                FROM editorial_release_rehearsals AS release
                LEFT JOIN editorial_release_packages AS package ON package.revision_id = release.revision_id
                WHERE release.rowid IN (
                    SELECT max(rowid) FROM editorial_release_rehearsals GROUP BY article_id
                )
                ORDER BY release.canonical_path
            """).fetchall()
        except sqlite3.OperationalError as error:
            raise ReleaseRejected("release_package_unavailable") from error
        if any(type(row["markdown"]) is not bytes
               or sha256(row["markdown"]).hexdigest() != row["checksum"]
               or row["markdown"] != _package_bytes(row["title"], row["canonical_path"], row["body"])
               for row in rows):
            raise ReleaseRejected("release_package_unavailable")
        return tuple(StagedIndexEntry(row["title"], row["canonical_path"], row["checksum"]) for row in rows)


def preview_content_index() -> tuple[StagedIndexEntry, ...]:
    """Read only revisions synchronized to the private destination."""
    with connect() as db:
        db.execute("BEGIN")
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'editorial_preview_destinations'"
        ).fetchone() is None:
            return ()
        entries = []
        for row in db.execute("""
            SELECT d.canonical_path AS destination, d.revision_id, r.title, r.body, r.canonical_path
            FROM editorial_preview_destinations AS d
            LEFT JOIN editorial_release_rehearsals AS r ON r.revision_id = d.revision_id
            ORDER BY d.canonical_path
        """):
            if row["canonical_path"] != row["destination"]:
                raise ReleaseRejected("preview_destination_stale")
            checksum = _verified_package(db, row["revision_id"], row["title"], row["canonical_path"], row["body"])
            entries.append(StagedIndexEntry(row["title"], row["canonical_path"], checksum))
        return tuple(entries)
