"""Synthetic release rehearsal with no deployment, network, or filesystem adapter."""

from dataclasses import dataclass
from hashlib import sha256
import json

from release_validation.gate import ReleaseApproval, ReleaseCandidate, validate_release


@dataclass(frozen=True)
class Snapshot:
    revision_id: str
    article_id: str
    canonical_path: str
    title: str
    body: str
    previous_revision: str | None
    restores_revision: str | None = None


class ReleaseRejected(ValueError):
    """Raised with a content-free reason."""


def rehearse(
    history: tuple[Snapshot, ...],
    article_id: str,
    candidate: ReleaseCandidate,
    approval: ReleaseApproval,
    *,
    expected_revision: str | None,
    restore_revision: str | None = None,
) -> tuple[Snapshot, ...]:
    """Append an approved release to an in-memory synthetic history."""
    report = validate_release(candidate, approval)
    if not report.approved:
        raise ReleaseRejected("release_validation_failed")
    if (not article_id or len(article_id) > 80 or not article_id.isascii()
            or not all(char.isalnum() or char in "-_" for char in article_id)):
        raise ReleaseRejected("invalid_article_id")

    revisions = tuple(item for item in history if item.article_id == article_id)
    current = revisions[-1] if revisions else None
    if any(item.article_id != article_id and item.canonical_path == candidate.canonical_path
           for item in history):
        raise ReleaseRejected("canonical_path_already_reserved")
    if current and current.canonical_path != candidate.canonical_path:
        raise ReleaseRejected("cannot_change_canonical_path")
    if restore_revision is not None:
        target = next((item for item in revisions if item.revision_id == restore_revision), None)
        if target is None or (target.title, target.body) != (candidate.title, candidate.body):
            raise ReleaseRejected("restore_content_mismatch")
    operation = json.dumps(
        [article_id, expected_revision, restore_revision, candidate.canonical_path,
         candidate.title, candidate.body],
        ensure_ascii=True, separators=(",", ":"),
    )
    revision_id = sha256(operation.encode("ascii")).hexdigest()
    if current and current.revision_id == revision_id:
        return history
    if expected_revision != (current.revision_id if current else None):
        raise ReleaseRejected("stale_revision")

    return (*history, Snapshot(
        revision_id, article_id, candidate.canonical_path,
        candidate.title, candidate.body, expected_revision, restore_revision,
    ))
