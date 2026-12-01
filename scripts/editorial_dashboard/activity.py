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
                SELECT 'Editorial review updated · ' || action, revision, occurred_at, id
                FROM editorial_review_events
                UNION ALL
                SELECT 'Editorial review updated · legacy snapshot', review.revision,
                       review.updated_at, review.draft_id
                FROM editorial_reviews AS review
                WHERE NOT EXISTS (
                    SELECT 1 FROM editorial_review_events AS event
                    WHERE event.draft_id = review.draft_id AND event.revision = review.revision
                )
            )
            ORDER BY occurred_at DESC, ordinal DESC, kind
            LIMIT 25
        """)]
