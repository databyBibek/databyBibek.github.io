"""Persistent local storage for synthetic editorial drafts."""

import os
import sqlite3
import stat
from contextlib import contextmanager
from pathlib import Path

ROOT = Path.home() / ".local/share/databybibek/editorial"
DATABASE = ROOT / "editorial.sqlite3"

def _private_path():
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    root = ROOT.resolve(strict=True)
    if root != ROOT.absolute() or DATABASE.parent != ROOT:
        raise PermissionError("Invalid private editorial storage path")
    if any((directory / ".git").is_file() or (directory / ".git" / "HEAD").is_file()
           for directory in (root, *root.parents)):
        raise PermissionError("Private editorial storage must be outside Git checkouts")
    directory = root.stat()
    if directory.st_uid != os.getuid() or directory.st_mode & 0o077:
        raise PermissionError("Editorial storage directory must be owner-only")

    path = root / DATABASE.name
    try:
        handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(handle)
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise PermissionError("Editorial database must be an owner-only regular file")
    return path


@contextmanager
def connect():
    db = sqlite3.connect(_private_path())
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def initialize():
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS drafts (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                revision INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS revisions (
                id INTEGER PRIMARY KEY,
                draft_id INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(draft_id, revision),
                FOREIGN KEY(draft_id) REFERENCES drafts(id)
            );
        """)

        cursor = db.execute("""
            INSERT OR IGNORE INTO drafts
                (id, title, content)
            VALUES (1, ?, ?)
        """, (
            "Understanding Cloud Printing Architecture",
            "Cloud printing provides a centralized approach "
            "to managing enterprise printing services.\n\n"
            "This is a synthetic demonstration article."
        ))

        if cursor.rowcount:
            db.execute("""
                INSERT INTO revisions
                    (draft_id, revision, title, content)
                SELECT id, revision, title, content
                FROM drafts WHERE id = 1
            """)


def get_draft(draft_id=1):
    with connect() as db:
        row = db.execute(
            "SELECT * FROM drafts WHERE id = ?",
            (draft_id,)
        ).fetchone()

        return dict(row) if row else None


def save_draft(title, content, expected_revision, draft_id=1):
    if not isinstance(title, str) or not isinstance(content, str):
        raise ValueError("Invalid draft content")

    if not title.strip() or not content.strip():
        raise ValueError("Title and content are required")

    if len(title) > 140 or len(content) > 32000:
        raise ValueError("Draft exceeds content limits")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")

        current = db.execute(
            "SELECT * FROM drafts WHERE id = ?",
            (draft_id,)
        ).fetchone()

        if current is None:
            raise ValueError("Draft not found")

        if current["revision"] != expected_revision:
            raise ValueError("Stale revision: reload the draft")

        if current["title"] == title and current["content"] == content:
            return dict(current)

        revision = current["revision"] + 1

        db.execute("""
            UPDATE drafts
            SET title = ?, content = ?, revision = ?,
                status = 'draft',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (title, content, revision, draft_id))

        db.execute("""
            INSERT INTO revisions
                (draft_id, revision, title, content)
            VALUES (?, ?, ?, ?)
        """, (draft_id, revision, title, content))

        row = db.execute(
            "SELECT * FROM drafts WHERE id = ?",
            (draft_id,)
        ).fetchone()

        return dict(row)


def get_revisions(draft_id=1):
    with connect() as db:
        rows = db.execute("""
            SELECT revision, title, content, created_at
            FROM revisions
            WHERE draft_id = ?
            ORDER BY revision DESC
        """, (draft_id,)).fetchall()

        return [dict(row) for row in rows]


if __name__ == "__main__":
    initialize()
    print("Editorial database initialized successfully.")
    print("Database:", DATABASE)
    print("Draft revision:", get_draft()["revision"])


def list_drafts():
    with connect() as db:
        rows = db.execute("""
            SELECT id, title, status, revision, updated_at
            FROM drafts
            ORDER BY updated_at DESC, id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def create_draft(title, content):
    if not isinstance(title, str) or not isinstance(content, str):
        raise ValueError("Invalid article")

    title = title.strip()

    if not title or not content.strip():
        raise ValueError("Title and content are required")

    if len(title) > 140 or len(content) > 32000:
        raise ValueError("Article exceeds content limits")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")

        cursor = db.execute("""
            INSERT INTO drafts
                (title, content, status, revision)
            VALUES (?, ?, 'draft', 1)
        """, (title, content))

        draft_id = cursor.lastrowid

        db.execute("""
            INSERT INTO revisions
                (draft_id, revision, title, content)
            VALUES (?, 1, ?, ?)
        """, (draft_id, title, content))

        row = db.execute(
            "SELECT * FROM drafts WHERE id = ?",
            (draft_id,)
        ).fetchone()

        return dict(row)
