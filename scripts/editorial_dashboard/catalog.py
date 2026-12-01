"""Revisioned private page, media descriptor, and article metadata management."""

import json
from pathlib import Path
import re

from .storage import connect


TAXONOMY = Path(__file__).resolve().parents[2] / "_data/dimensions.yml"
_KEY = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}\Z")
_LIMITS = {
    "pages": {"title": 140, "markdown": 32000, "seo_title": 140, "description": 300},
    "media": {"title": 140, "alt": 300, "caption": 400, "private_asset_id": 80},
    "articles": {"seo_title": 140, "description": 300, "series": 80},
}


def _taxonomy():
    from knowledge_classifier import load_taxonomy

    return load_taxonomy(TAXONOMY)


def _payload(kind, data):
    fields = _LIMITS[kind]
    extras = {"categories", "tags"} if kind == "articles" else set()
    if not isinstance(data, dict) or set(data) != fields.keys() | extras:
        raise ValueError("invalid_catalog_fields")
    for key, cap in fields.items():
        if type(data[key]) is not str or len(data[key]) > cap or "\x00" in data[key]:
            raise ValueError("invalid_catalog_value")
    if kind == "pages" and not data["title"].strip():
        raise ValueError("title_required")
    if kind == "media" and (not data["alt"].strip() or not _ID.fullmatch(data["private_asset_id"])):
        raise ValueError("media_descriptor_invalid")
    if kind == "articles":
        for key in extras:
            values = data[key]
            if (type(values) is not list or len(values) > 16
                    or any(type(value) is not str or len(value) > 100 for value in values)
                    or len(set(values)) != len(values)):
                raise ValueError("invalid_catalog_list")
        if data["categories"] or data["series"]:
            taxonomy = _taxonomy()
            categories = {category.category_id: category for category in taxonomy.categories}
            if not set(data["categories"]).issubset(categories):
                raise ValueError("unknown_category")
            series_ids = {
                series.series_id for key in data["categories"]
                for subcategory in categories[key].subcategories for series in subcategory.learning_series
            }
            if data["series"] and data["series"] not in series_ids:
                raise ValueError("unknown_series")
        if any(not _KEY.fullmatch(tag) for tag in data["tags"]):
            raise ValueError("invalid_tag")
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def _ensure(db):
    db.execute("""CREATE TABLE IF NOT EXISTS catalog_versions (
        kind TEXT NOT NULL,
        item_key TEXT NOT NULL,
        revision INTEGER NOT NULL,
        payload TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(kind, item_key, revision)
    )""")


def _result(row):
    result = dict(row)
    result["payload"] = json.loads(result["payload"])
    return result


def _check_key(kind, key):
    if kind not in _LIMITS or type(key) is not str or len(key) > 80 or not _KEY.fullmatch(key):
        raise ValueError("invalid_catalog_key")
    if kind == "articles" and not re.fullmatch(r"[1-9][0-9]{0,15}", key):
        raise ValueError("invalid_article_id")


def catalog_history(kind, key):
    _check_key(kind, key)
    with connect() as db:
        _ensure(db)
        return [_result(row) for row in db.execute(
            """SELECT * FROM catalog_versions WHERE kind = ? AND item_key = ? ORDER BY revision DESC""",
            (kind, key),
        )]


def save_catalog(kind, key, data, expected_revision):
    _check_key(kind, key)
    if type(expected_revision) is not int or expected_revision < 0:
        raise ValueError("invalid_catalog_revision")
    payload = _payload(kind, data)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        _ensure(db)
        if kind == "articles" and db.execute("SELECT 1 FROM drafts WHERE id = ?", (int(key),)).fetchone() is None:
            raise ValueError("article_not_found")
        latest = db.execute(
            "SELECT * FROM catalog_versions WHERE kind = ? AND item_key = ? ORDER BY revision DESC LIMIT 1",
            (kind, key),
        ).fetchone()
        current = latest["revision"] if latest else 0
        if current != expected_revision:
            raise ValueError("stale_catalog_revision")
        if latest and latest["payload"] == payload:
            return _result(latest)
        row = db.execute(
            "INSERT INTO catalog_versions (kind, item_key, revision, payload) VALUES (?, ?, ?, ?) RETURNING *",
            (kind, key, current + 1, payload),
        ).fetchone()
        return _result(row)


def list_catalog(kind, *, after=""):
    """List one page of private catalog keys without returning revision bodies."""
    if type(kind) is not str or kind not in _LIMITS:
        raise ValueError("invalid_catalog_kind")
    if after:
        _check_key(kind, after)
    elif after != "":
        raise ValueError("invalid_catalog_cursor")
    with connect() as db:
        _ensure(db)
        rows = db.execute("""
            SELECT item_key, max(revision) AS revision
            FROM catalog_versions
            WHERE kind = ? AND item_key > ?
            GROUP BY item_key
            ORDER BY item_key
            LIMIT 51
        """, (kind, after)).fetchall()
        return {
            "items": [dict(row) for row in rows[:50]],
            "next_after": rows[49]["item_key"] if len(rows) > 50 else None,
        }
