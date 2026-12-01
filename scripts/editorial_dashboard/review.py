"""Synthetic editorial review workflow.

Not a production release authorization mechanism.
"""

import hashlib
import json
if __package__:
    from .storage import connect
else:
    from storage import connect


def digest(row):
    payload = json.dumps(
        {
            "id": row["id"],
            "revision": row["revision"],
            "title": row["title"],
            "content": row["content"]
        },
        sort_keys=True,
        ensure_ascii=False
    ).encode("utf-8")

    return hashlib.sha256(payload).hexdigest()


def initialize_review():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS editorial_reviews (
                draft_id INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                content_digest TEXT NOT NULL,
                state TEXT NOT NULL
                    CHECK(state IN ('review', 'approved')),
                updated_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(draft_id, revision),
                FOREIGN KEY(draft_id) REFERENCES drafts(id)
            )
        """)


def get_review(draft_id):
    with connect() as db:
        draft = db.execute(
            "SELECT * FROM drafts WHERE id = ?",
            (draft_id,)
        ).fetchone()

        if draft is None:
            raise ValueError("Article not found")

        record = db.execute("""
            SELECT * FROM editorial_reviews
            WHERE draft_id = ? AND revision = ?
        """, (draft_id, draft["revision"])).fetchone()

        state = "draft"

        if record and record["content_digest"] == digest(draft):
            state = record["state"]

        return {
            "draft_id": draft_id,
            "revision": draft["revision"],
            "state": state
        }


def transition(draft_id, expected_revision, action):
    if action not in ("submit", "approve", "return"):
        raise ValueError("Invalid review action")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")

        draft = db.execute(
            "SELECT * FROM drafts WHERE id = ?",
            (draft_id,)
        ).fetchone()

        if draft is None:
            raise ValueError("Article not found")

        if draft["revision"] != expected_revision:
            raise ValueError("Stale revision")

        fingerprint = digest(draft)

        record = db.execute("""
            SELECT * FROM editorial_reviews
            WHERE draft_id = ? AND revision = ?
        """, (draft_id, expected_revision)).fetchone()

        state = "draft"

        if record and record["content_digest"] == fingerprint:
            state = record["state"]

        if action == "submit":
            if state != "draft":
                raise ValueError("Article already submitted")

            next_state = "review"

        elif action == "approve":
            if state != "review":
                raise ValueError("Review required")

            next_state = "approved"

        else:
            db.execute("""
                DELETE FROM editorial_reviews
                WHERE draft_id = ? AND revision = ?
            """, (draft_id, expected_revision))

            return {
                "draft_id": draft_id,
                "revision": expected_revision,
                "state": "draft"
            }

        db.execute("""
            INSERT INTO editorial_reviews
                (draft_id, revision, content_digest, state)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(draft_id, revision)
            DO UPDATE SET
                content_digest = excluded.content_digest,
                state = excluded.state,
                updated_at = CURRENT_TIMESTAMP
        """, (
            draft_id,
            expected_revision,
            fingerprint,
            next_state
        ))

        return {
            "draft_id": draft_id,
            "revision": expected_revision,
            "state": next_state
        }
