"""Owner-only workflow for private synthetic inquiry records."""

from .storage import connect


def _ensure(db):
    db.execute("""CREATE TABLE IF NOT EXISTS editorial_inquiries (
        id INTEGER PRIMARY KEY,
        subject TEXT NOT NULL,
        topic TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('new','reviewed','archived')),
        revision INTEGER NOT NULL CHECK(revision > 0)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS editorial_inquiry_events (
        id INTEGER PRIMARY KEY,
        inquiry_id INTEGER NOT NULL REFERENCES editorial_inquiries(id),
        revision INTEGER NOT NULL,
        status TEXT NOT NULL,
        happened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(inquiry_id, revision)
    )""")


def seed_inquiry():
    """Create a fixed record only in the synthetic Studio workspace."""
    with connect() as db:
        _ensure(db)
        db.execute("""INSERT OR IGNORE INTO editorial_inquiries VALUES
                   (1, 'Sample inquiry: hands-on network learning', 'Training', 'new', 1)""")


def list_inquiries():
    with connect() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'editorial_inquiries'").fetchone() is None:
            return []
        return [dict(row) for row in db.execute("""
            SELECT id, subject, topic, status, revision FROM editorial_inquiries
            ORDER BY id DESC LIMIT 50
        """)]


def update_inquiry(identifier, revision, status):
    if type(identifier) is not int or type(revision) is not int or status not in ("reviewed", "archived"):
        raise ValueError("invalid_inquiry_review")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM editorial_inquiries WHERE id = ?", (identifier,)).fetchone()
        allowed = {"new": "reviewed", "reviewed": "archived"}
        if row is None or row["revision"] != revision or allowed.get(row["status"]) != status:
            raise ValueError("stale_inquiry_review")
        db.execute("UPDATE editorial_inquiries SET status = ?, revision = ? WHERE id = ?",
                   (status, revision + 1, identifier))
        db.execute("INSERT INTO editorial_inquiry_events(inquiry_id, revision, status) VALUES (?, ?, ?)",
                   (identifier, revision + 1, status))
