"""Bounded owner-only history reconstructed from committed editorial revisions."""

from .storage import connect


def recent_activity():
    with connect() as db:
        return [dict(row) for row in db.execute("""
            SELECT kind, revision, occurred_at
            FROM (
                SELECT 'Article revision' AS kind, revision, created_at AS occurred_at,
                       id AS ordinal
                FROM revisions
                UNION ALL
                SELECT 'Website settings revision', revision, created_at, revision
                FROM website_settings_history
                UNION ALL
                SELECT 'Editorial review updated', revision, updated_at, draft_id
                FROM editorial_reviews
            )
            ORDER BY occurred_at DESC, ordinal DESC, kind
            LIMIT 25
        """)]
