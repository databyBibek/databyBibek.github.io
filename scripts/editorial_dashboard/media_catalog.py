"""Bounded private ingestion of synthetic raster media for pilot use."""

from base64 import b64decode
from hashlib import sha256
from io import BytesIO

from .storage import connect


MAX_IMAGE_BYTES = 100_000
MAX_ASSETS = 40


def import_synthetic_raster(encoded, *, synthetic):
    """Accept synthetic PNG/JPEG/WebP and retain a private metadata-free preview."""
    if synthetic is not True or type(encoded) is not str or len(encoded) > 134_000:
        raise ValueError("synthetic_media_required")

    from PIL import Image
    from visual_intelligence.contracts import VisualRights, VisualSource
    from visual_intelligence.images import ImageLimits, analyze_image

    data = b64decode(encoded, validate=True)
    source_hash = sha256(data).hexdigest()
    analysis = analyze_image(
        data, source=VisualSource("synthetic-studio", source_hash, "1"),
        rights=VisualRights(retain_original=True, process_original=True),
        limits=ImageLimits(max_bytes=MAX_IMAGE_BYTES, max_pixels=160_000, max_side=600,
                           max_metadata_bytes=16_000),
    )
    with Image.open(BytesIO(data)) as uploaded:
        with uploaded.convert("RGB") as pixels:
            pixels.info.clear()
            out = BytesIO()
            pixels.save(out, format="PNG")
    payload = out.getvalue()
    asset_id = sha256(payload).hexdigest()
    metadata = analysis.metadata
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS catalog_rasters (
            asset_id TEXT PRIMARY KEY,
            png BLOB NOT NULL
        )""")
        if db.execute("SELECT 1 FROM catalog_rasters WHERE asset_id = ?", (asset_id,)).fetchone() is None:
            if db.execute("SELECT count(*) FROM catalog_rasters").fetchone()[0] >= MAX_ASSETS:
                raise ValueError("private_media_capacity")
            db.execute("INSERT INTO catalog_rasters VALUES (?, ?)", (asset_id, payload))
    return {"asset_id": asset_id, "width": metadata.width, "height": metadata.height}


def read_private_raster(asset_id):
    """Return one checksum-verified local thumbnail to the authenticated Studio."""
    import re

    if type(asset_id) is not str or not re.fullmatch(r"[0-9a-f]{64}", asset_id):
        raise ValueError("invalid_asset_id")
    with connect() as db:
        exists = db.execute("""
            SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'catalog_rasters'
        """).fetchone()
        row = db.execute("SELECT png FROM catalog_rasters WHERE asset_id = ?", (asset_id,)).fetchone() if exists else None
    if row is None:
        return None
    payload = row[0]
    if type(payload) is not bytes or not 0 < len(payload) <= 500_000 or sha256(payload).hexdigest() != asset_id:
        raise ValueError("private_asset_integrity_failed")
    return payload
