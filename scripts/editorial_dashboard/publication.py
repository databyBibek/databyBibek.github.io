"""Owner-initiated local release rehearsal. Contains no public destination adapter."""

from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
import json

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



def _release_package(db, snapshot):
    # JSON string literals are YAML-compatible and keep metadata within one line.
    markdown = (
        "---\nlayout: post\n"
        f"title: {json.dumps(snapshot.title, ensure_ascii=True)}\n"
        f"permalink: {json.dumps(snapshot.canonical_path)}\n"
        f"---\n\n{snapshot.body}\n"
    ).encode("utf-8")
    db.execute("""CREATE TABLE IF NOT EXISTS editorial_release_packages (
        revision_id TEXT PRIMARY KEY REFERENCES editorial_release_rehearsals(revision_id),
        checksum TEXT NOT NULL,
        markdown BLOB NOT NULL
    )""")
    db.execute(
        "INSERT OR IGNORE INTO editorial_release_packages VALUES (?, ?, ?)",
        (snapshot.revision_id, sha256(markdown).hexdigest(), markdown),
    )

def stage_owner_release(
    action: OwnerAction,
    candidate: ReleaseCandidate,
    *,
    authenticate_owner: Callable[[str], str | None],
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
        return snapshot
