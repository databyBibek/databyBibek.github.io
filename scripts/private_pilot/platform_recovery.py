"""Comprehensive recovery exercise for built-in synthetic state only."""

from base64 import b64encode
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
from unittest.mock import patch

from editorial_dashboard import review, storage, website_settings
from editorial_dashboard.catalog import save_catalog
from editorial_dashboard.media_catalog import import_synthetic_raster
from editorial_dashboard.preview_index import IndexAction, IndexMetadata, index_digest, preview_master_index, synchronize_index
from editorial_dashboard.publication import OwnerAction, ReleaseRejected, preview_content_index, stage_owner_release
from inference_broker import InferenceLimits
from inference_budget import SQLiteBudget
from private_library.contracts import DiscoverySnapshot, Observation, Rights, SourceIdentity
from private_operations.intake import PROVIDER, SCOPE, Policy
from private_operations.scheduler import OfflineScheduler
from private_pilot.offline_queue import MIME, extract, initialize
from private_pilot.restore_drill import PilotError, _rehearse_group
from release_validation.gate import Claim, Evidence, ReleaseCandidate, digest_candidate


STORES = ("registry.sqlite3", "editorial.sqlite3", "budget.sqlite3")
LIMITS = InferenceLimits(2, 32, 16, 32, 2)
POLICY = Policy(lease_seconds=4)
GRANT = Rights("owned", "internal", True, "denied")


def _require(condition, error):
    if not condition:
        raise PilotError(error)


def _queue(root, at):
    return OfflineScheduler(root / STORES[0], supported_mime_types=MIME, clock=lambda: at, policy=POLICY)


def _studio(root):
    return patch.multiple(storage, ROOT=root, DATABASE=root / STORES[1])


def _budget(root):
    return SQLiteBudget(root / STORES[2])


def _seed(root):
    from PIL import Image

    with _queue(root, 1) as queue:
        initialize(queue)
        _require(queue.run_due(extract) == {"completed": 1, "held": 1}, "fixture_queue")
    with _queue(root, 3601) as queue:
        interrupted = queue.claim_due()
        lease = queue.claim(interrupted.source_id, expected_revision="1", deadline=interrupted.expires_at)
        _require(lease is not None, "fixture_queue")
        extra, = queue.reconcile(DiscoverySnapshot(SCOPE, 3601, False, (
            Observation(SourceIdentity(PROVIDER, "fixture-revoked"), "1", "text/plain"),
        )))
        queue.set_rights(extra.source_id, "1", GRANT)
        queue.enqueue(extra.source_id, "1", due_at=3602)
    with _studio(root):
        storage.initialize()
        review.initialize_review()
        website_settings.initialize_settings()
        body = "A queue holds pending jobs."
        draft = storage.create_draft("Queue basics", body)
        review.transition(draft["id"], 1, "submit")
        review.transition(draft["id"], 1, "approve")
        candidate = ReleaseCandidate(
            "backup-fixture", draft["title"], body, "/blog/queue-basics/",
            (Claim(body, ("fixture",)),),
            (Evidence("fixture", body, "https://example.org/queues", True, True),),
        )
        owner_action = OwnerAction(draft["id"], 1, digest_candidate(candidate), None, "fixture", True)
        staged = stage_owner_release(owner_action, candidate, synchronize_preview=True,
                                     authenticate_owner=lambda _: "fixture-owner")
        meta = IndexMetadata("D06", ("D06-it-automation",), ("queue",))
        synchronize_index(IndexAction(staged.canonical_path, staged.revision_id, 0,
                                      index_digest(meta), "fixture", True),
                          meta, authenticate_owner=lambda _: "fixture-owner")
        raster = BytesIO()
        with Image.new("RGB", (12, 12), "#148877") as image:
            image.save(raster, format="PNG")
        asset = import_synthetic_raster(b64encode(raster.getvalue()).decode("ascii"), synthetic=True)["asset_id"]
        save_catalog("media", "sample-diagram", {
            "title": "Sample diagram", "alt": "Synthetic raster", "caption": "", "private_asset_id": asset,
        }, 0)
        with storage.connect() as db:
            db.execute("CREATE TABLE fixture_lineage(draft_id INTEGER REFERENCES drafts(id), source_id TEXT NOT NULL)")
            db.execute("INSERT INTO fixture_lineage VALUES (?, ?)", (draft["id"], interrupted.source_id))
        current = website_settings.get_settings()
        website_settings.save_settings({**current["configuration"], "homepage_heading": "Synthetic recovery"}, 1)
    budget = _budget(root)
    budget.initialize(LIMITS)
    _require(budget.reserve(LIMITS, 16, 1), "fixture_budget")
    return interrupted.source_id, extra.source_id, draft["id"], asset, owner_action, candidate


def _changes_after_snapshot(root, seed):
    _, revoked, draft, *_ = seed
    with _queue(root, 3602) as queue:
        queue.set_rights(revoked, "1", Rights())
    with _studio(root):
        review.transition(draft, 1, "return")
    budget = _budget(root)
    _require(budget.reserve(LIMITS, 16, 1), "fixture_budget")
    return seed, budget.usage(LIMITS)


def _verify_restored(root, checkpoint):
    (interrupted, revoked, draft, asset, action, candidate), floor = checkpoint
    # Treat archived grants as historical. Reapply only the synthetic grant supplied by the
    # independent exercise, while workers and publication remain unavailable.
    with _queue(root, 3605) as queue:
        with queue._transaction(write=False):
            sources = [tuple(row) for row in queue._db.execute("SELECT source_id, revision FROM revisions")]
        for source, revision in sources:
            queue.set_rights(source, revision, Rights())
        _require(queue.claim(revoked, expected_revision="1") is None, "revoked_source_reactivated")
        queue.set_rights(interrupted, "1", GRANT)
        _require(queue.run_due(extract) == {"held": 1, "completed": 1}, "recovery_queue_mismatch")
        _require(queue.run_due(extract) == {}, "recovery_duplicate_work")
        _require(len(queue.read_units(interrupted, "1")) == 1, "recovery_duplicate_evidence")
        _require(any(event["event"] == "lease_expired" for event in queue.queue_snapshot()["events"]),
                 "recovery_lease_missing")
    with _studio(root):
        _require(len(preview_master_index()) == 1, "restored_index_mismatch")
        with storage.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM editorial_reviews")
            db.execute("DELETE FROM editorial_preview_destinations")
            history = [row[0] for row in db.execute("SELECT action FROM editorial_review_events ORDER BY id")]
            record = db.execute("SELECT png FROM catalog_rasters WHERE asset_id = ?", (asset,)).fetchone()
            lineage = db.execute("SELECT source_id FROM fixture_lineage WHERE draft_id = ?", (draft,)).fetchone()
            _require(lineage is not None and lineage[0] == interrupted, "recovery_lineage_mismatch")
            _require(history == ["submit", "approve"] and record and sha256(record[0]).hexdigest() == asset,
                     "recovery_editorial_assets")
            _require(db.execute("SELECT count(*) FROM editorial_preview_journal").fetchone()[0] == 1,
                     "recovery_release_history")
        _require(review.get_review(draft)["state"] == "draft"
                 and preview_content_index() == ()
                 and website_settings.get_settings()["revision"] == 2, "recovery_editorial_state")
        try:
            stage_owner_release(action, candidate, synchronize_preview=True,
                                authenticate_owner=lambda _: "fixture-owner")
        except ReleaseRejected as error:
            _require(str(error) == "editorial_review_required", "restore_review_gate_mismatch")
        else:
            raise PilotError("restore_review_gate_bypassed")
    budget = _budget(root)
    _require(budget.reconcile_recovery(LIMITS, floor) == floor
             and not budget.reserve(LIMITS, 16, 1), "recovery_budget_reset")


def rehearse_platform(scratch=None):
    result = _rehearse_group(scratch, stores=STORES, format_id="dbb-synthetic-platform-v2",
                             seed_group=_seed, after_snapshot=_changes_after_snapshot, verify_group=_verify_restored)
    return {**asdict(result), "revocations_fenced": True, "expired_lease_recovered": True,
            "consumed_budget_reconciled": True}


if __name__ == "__main__":
    print(json.dumps(rehearse_platform(), sort_keys=True))
