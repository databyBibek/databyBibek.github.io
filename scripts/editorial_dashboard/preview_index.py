"""Revision-bound Master Content Index rehearsal in private SQLite."""

from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
import re
import unicodedata

from knowledge_classifier import load_taxonomy
from release_validation.gate import _INJECTION, _SENSITIVE, _UNSAFE_MARKUP, _has_control, _has_private_address
from .publication import ReleaseRejected, _verified_package
from .review import digest
from .storage import connect


@dataclass(frozen=True)
class IndexMetadata:
    dimension: str
    categories: tuple[str, ...]
    tags: tuple[str, ...] = ()
    series: str = ""
    seo_title: str = ""
    seo_description: str = ""
    archived: bool = False


@dataclass(frozen=True)
class IndexAction:
    path: str
    release_revision: str
    expected_generation: int
    metadata_digest: str
    credential: str = field(repr=False)
    confirmed: bool = False


def _payload(metadata):
    if type(metadata) is not IndexMetadata or type(metadata.archived) is not bool:
        raise ValueError("invalid_index_metadata")
    taxonomy = load_taxonomy()
    categories = {row.category_id: row for row in taxonomy.categories if row.dimension_id == metadata.dimension}
    if (not categories or type(metadata.categories) is not tuple or not 1 <= len(metadata.categories) <= 16
            or any(type(category) is not str or category not in categories for category in metadata.categories)
            or len(set(metadata.categories)) != len(metadata.categories)):
        raise ValueError("invalid_index_categories")
    series = {series.series_id for category in metadata.categories
              for subcategory in categories[category].subcategories for series in subcategory.learning_series}
    if type(metadata.series) is not str or metadata.series and metadata.series not in series:
        raise ValueError("invalid_index_series")
    if (type(metadata.tags) is not tuple or len(metadata.tags) > 16
            or any(type(tag) is not str or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", tag)
                   or len(tag) > 64 for tag in metadata.tags)
            or len(set(metadata.tags)) != len(metadata.tags)):
        raise ValueError("invalid_index_tags")
    for text, limit in ((metadata.seo_title, 140), (metadata.seo_description, 300)):
        if type(text) is not str or len(text) > limit or _has_control(text):
            raise ValueError("invalid_index_seo")
        visible = unicodedata.normalize("NFKC", text)
        if (_SENSITIVE.search(visible) or _UNSAFE_MARKUP.search(visible)
                or _INJECTION.search(visible) or _has_private_address(visible)):
            raise ValueError("invalid_index_seo")
    return json.dumps(asdict(metadata), sort_keys=True, separators=(",", ":"))


def index_digest(metadata):
    return sha256(_payload(metadata).encode()).hexdigest()


def _has_table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone()


def _resolve_release(db, path):
    if not _has_table(db, "editorial_preview_destinations"):
        raise ReleaseRejected("preview_not_synchronized")
    row = db.execute("""
        SELECT release.* FROM editorial_preview_destinations AS destination
        JOIN editorial_release_rehearsals AS release ON release.revision_id = destination.revision_id
        WHERE destination.canonical_path = ? AND release.canonical_path = destination.canonical_path
    """, (path,)).fetchone()
    if row is None:
        raise ReleaseRejected("preview_not_synchronized")
    checksum = _verified_package(db, row["revision_id"], row["title"], row["canonical_path"], row["body"])
    return row, checksum


def synchronize_index(action, metadata, *, authenticate_owner):
    """Append an exact metadata decision after verifying the current preview and editorial review."""
    if action.confirmed is not True:
        raise ReleaseRejected("explicit_owner_action_required")
    owner = authenticate_owner(action.credential) if action.credential else None
    if not owner:
        raise ReleaseRejected("owner_authentication_required")
    payload = _payload(metadata)
    if (type(action.expected_generation) is not int or action.expected_generation < 0
            or sha256(payload.encode()).hexdigest() != action.metadata_digest):
        raise ReleaseRejected("index_metadata_mismatch")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row, checksum = _resolve_release(db, action.path)
        if row["revision_id"] != action.release_revision:
            raise ReleaseRejected("stale_index_release")
        draft = db.execute("SELECT * FROM drafts WHERE id = ?", (row["article_id"].removeprefix("draft-"),)).fetchone()
        approval = db.execute("""
            SELECT content_digest FROM editorial_reviews
            WHERE draft_id = ? AND revision = ? AND state = 'approved'
        """, (row["article_id"].removeprefix("draft-"), row["draft_revision"])).fetchone()
        if (draft is None or approval is None or draft["revision"] != row["draft_revision"]
                or (draft["title"], draft["content"]) != (row["title"], row["body"])
                or approval["content_digest"] != digest(draft)):
            raise ReleaseRejected("editorial_review_required")
        db.execute("""CREATE TABLE IF NOT EXISTS preview_index_history(
            article_id TEXT NOT NULL,
            canonical_path TEXT NOT NULL,
            generation INTEGER NOT NULL,
            revision_id TEXT NOT NULL REFERENCES editorial_release_packages(revision_id),
            package_checksum TEXT NOT NULL,
            metadata TEXT NOT NULL,
            metadata_digest TEXT NOT NULL,
            owner TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(article_id, generation),
            UNIQUE(canonical_path, generation)
        )""")
        latest = db.execute("""
            SELECT * FROM preview_index_history WHERE article_id = ? ORDER BY generation DESC LIMIT 1
        """, (row["article_id"],)).fetchone()
        generation = latest["generation"] if latest else 0
        if latest and latest["canonical_path"] != action.path:
            raise ReleaseRejected("index_canonical_path_changed")
        if latest and latest["metadata"] == payload and latest["revision_id"] == action.release_revision:
            if action.expected_generation in (generation, generation - 1):
                if authenticate_owner(action.credential) != owner:
                    raise ReleaseRejected("owner_authentication_required")
                return generation
        if action.expected_generation != generation:
            raise ReleaseRejected("stale_index_generation")
        db.execute("""
            INSERT INTO preview_index_history(article_id, canonical_path, generation, revision_id,
                package_checksum, metadata, metadata_digest, owner) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (row["article_id"], action.path, generation + 1, action.release_revision,
              checksum, payload, action.metadata_digest, owner))
        if authenticate_owner(action.credential) != owner:
            raise ReleaseRejected("owner_authentication_required")
        return generation + 1


def preview_master_index():
    """Rebuild a minimized discovery index from SQLite. Hold if a destination has drifted."""
    with connect() as db:
        db.execute("BEGIN")
        return _read_index(db)


def _read_index(db, *, include_packages=False):
    if not _has_table(db, "preview_index_history"):
        return ()
    entries = []
    for entry in db.execute("""
        SELECT history.* FROM preview_index_history AS history
        WHERE history.generation = (
            SELECT max(generation) FROM preview_index_history WHERE article_id = history.article_id
        )
        ORDER BY canonical_path
    """):
        row, checksum = _resolve_release(db, entry["canonical_path"])
        if ((row["revision_id"], checksum) != (entry["revision_id"], entry["package_checksum"])
                or sha256(entry["metadata"].encode()).hexdigest() != entry["metadata_digest"]):
            raise ReleaseRejected("preview_index_out_of_sync")
        meta = json.loads(entry["metadata"])
        normalized = IndexMetadata(**{**meta, "categories": tuple(meta["categories"]), "tags": tuple(meta["tags"])})
        if _payload(normalized) != entry["metadata"]:
            raise ReleaseRejected("preview_index_out_of_sync")
        record = {
            "article_id": entry["article_id"], "canonical_path": entry["canonical_path"],
            "title": row["title"], "revision": row["draft_revision"], "generation": entry["generation"],
            "status": "archived" if meta["archived"] else "preview", "metadata": meta,
        }
        entries.append((record, row["body"], checksum) if include_packages else record)
    return tuple(entries)



def _write_discovery_fixture(directory, entries, *, before_commit=None):
    """Replace a single discovery manifest, preserving the preceding file on interruption."""
    import os
    from tempfile import NamedTemporaryFile

    path = directory / "master-index.json"
    with NamedTemporaryFile(mode="w", dir=directory, encoding="utf-8", delete=False) as staged:
        temporary = directory / os.path.basename(staged.name)
        try:
            json.dump({"articles": [entry for entry in entries if entry["status"] == "preview"]},
                      staged, ensure_ascii=True, sort_keys=True)
            staged.flush()
            os.fsync(staged.fileno())
            if before_commit is not None:
                before_commit()
            os.replace(temporary, path)
            descriptor = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        finally:
            temporary.unlink(missing_ok=True)
    return path


def rehearse_discovery_export():
    """Verify the minimized website discovery fixture inside disposable local storage."""
    from pathlib import Path
    from tempfile import TemporaryDirectory

    entries = preview_master_index()
    with TemporaryDirectory(prefix="dbb-preview-index-") as folder:
        path = _write_discovery_fixture(Path(folder), entries)
        articles = json.loads(path.read_text())["articles"]
        if articles != [entry for entry in entries if entry["status"] == "preview"]:
            raise ReleaseRejected("preview_export_mismatch")
        return {"discoverable": len(articles), "archived": len(entries) - len(articles)}


def synchronized_index_target(path):
    with connect() as db:
        db.execute("BEGIN")
        row, _ = _resolve_release(db, path)
        return row["revision_id"], row["draft_revision"]
