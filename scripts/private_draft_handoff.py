"""Synthetic, local Phase C/D/E to H.2 handoff. This module exposes no endpoint."""

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from typing import Literal

from editorial_intelligence import Action, Article, Evidence, Plan
from grounded_drafts.contracts import (
    DraftKind, DraftRequest, EvidenceItem, EvidenceKind, EvidenceRef, SectionRole,
)
from grounded_drafts.engine import MAX_CLAIMS, MAX_EXCERPT, draft_article
from private_library.contracts import Rights
from private_library.sqlite_registry import SQLiteRegistry, _decode_location, _private_database


ROLES = {
    SectionRole.CONTEXT: "Context",
    SectionRole.PROCEDURE: "Procedure",
    SectionRole.OBSERVATION: "Observations",
    SectionRole.LIMITATIONS: "Limitations",
}


@dataclass(frozen=True)
class UnitDesignation:
    reference: EvidenceRef = field(repr=False)
    evidence_kind: EvidenceKind
    section_role: SectionRole


@dataclass(frozen=True)
class HandoffRequest:
    plan: Plan = field(repr=False)
    title: str = field(repr=False)
    kind: DraftKind
    designations: tuple[UnitDesignation, ...] = field(repr=False)
    approved_for_drafting: bool = False


@dataclass(frozen=True)
class HandoffResult:
    status: Literal["staged", "reused", "held"]
    draft_id: int | None = None
    imported_revision: int | None = None
    reason: str | None = None


@dataclass(frozen=True)
class _Resolved:
    item: EvidenceItem = field(repr=False)
    authorization_event: int = field(repr=False)


class _EvidenceHeld(ValueError):
    pass


def _held(reason):
    return HandoffResult("held", reason=reason)


def _synthetic(value):
    return isinstance(value, str) and (value == "synthetic" or value.startswith("synthetic-"))


def _safe_label(value, limit):
    return (isinstance(value, str) and 1 <= len(value) <= limit and bool(value.strip())
            and all(ord(character) >= 32 and ord(character) != 127 for character in value))


def _valid_plan(request):
    if not isinstance(request, HandoffRequest) or request.approved_for_drafting is not True:
        return False
    plan = request.plan
    if not isinstance(plan, Plan) or not isinstance(plan.action, Action) or plan.action not in (
        Action.CREATE, Action.REVISE, Action.EXTEND_SERIES,
    ):
        return False
    if not (_safe_label(plan.proposal_id, 512) and _safe_label(request.title, 140)
            and isinstance(request.kind, DraftKind)
            and isinstance(plan.evidence, tuple) and isinstance(request.designations, tuple)
            and 1 <= len(plan.evidence) == len(request.designations) <= MAX_CLAIMS
            and (plan.category_id is None or _safe_label(plan.category_id, 512))):
        return False
    if plan.action == Action.CREATE:
        return plan.article is None
    article = plan.article
    return bool(
        isinstance(article, Article) and _safe_label(article.article_id, 512) and _safe_label(article.canonical_url, 1_024)
        and article.canonical_url.startswith("/") and not article.canonical_url.startswith("//")
        and "\\" not in article.canonical_url
        and (article.series_id is None or _safe_label(article.series_id, 512))
        and (plan.action != Action.EXTEND_SERIES or article.series_id is not None)
    )


def _resolve(registry, request):
    """Read only while the caller holds the registry transaction."""
    designations = {}
    for entry in request.designations:
        if (not isinstance(entry, UnitDesignation) or not isinstance(entry.reference, EvidenceRef)
                or not isinstance(entry.evidence_kind, EvidenceKind) or not isinstance(entry.section_role, SectionRole)):
            raise _EvidenceHeld
        ref = entry.reference
        key = ref.source_id, ref.revision, ref.unit_key
        if any(not _safe_label(value, 512) for value in key) or key in designations:
            raise _EvidenceHeld
        designations[key] = entry

    result = []
    for planned in request.plan.evidence:
        if (not isinstance(planned, Evidence) or planned.reviewed is not True
                or not isinstance(planned.rights, Rights) or planned.rights.processing is not True):
            raise _EvidenceHeld
        key = planned.source_id, planned.revision_id, planned.unit_id
        if any(not _safe_label(value, 512) for value in key):
            raise _EvidenceHeld
        designation = designations.pop(key, None)
        if designation is None or designation.reference.locator != planned.locator:
            raise _EvidenceHeld
        # This prototype uses the same private registry access rules as read_units,
        # plus a current, completed synthetic-revision requirement.
        row = registry._revision(planned.source_id, planned.revision_id)
        rights = registry._rights(row)
        if (
            not _synthetic(row["provider"])
            or row["current_revision"] != planned.revision_id
            or row["availability"] != "available"
            or row["status"] != "completed"
            or rights.processing is not True or not rights.permits_processing
            or rights != planned.rights
        ):
            raise _EvidenceHeld
        unit = registry._db.execute(
            """SELECT * FROM units WHERE revision_id = ? AND unit_key = ?
               AND length(content) <= ? AND instr(content, char(0)) = 0""",
            (row["id"], planned.unit_id, MAX_EXCERPT),
        ).fetchone()
        if unit is None or unit["quality"] != "usable":
            raise _EvidenceHeld
        try:
            locator = _decode_location(unit["location_kind"], unit["location_json"])
        except (KeyError, TypeError, ValueError):
            raise _EvidenceHeld from None
        if locator != planned.locator:
            raise _EvidenceHeld
        # Detect changes even if a revoked grant was restored during provider work.
        event = registry._db.execute(
            "SELECT COALESCE(MAX(id), 0) FROM events WHERE revision_id = ?", (row["id"],),
        ).fetchone()[0]
        ref = EvidenceRef(planned.source_id, planned.revision_id, planned.unit_id, locator)
        result.append(_Resolved(EvidenceItem(
            ref, unit["content"], designation.evidence_kind, designation.section_role,
            rights, "usable", True, True,
        ), event))
    return tuple(result)


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _citation(ref):
    return {
        "source_id": ref.source_id,
        "revision": ref.revision,
        "unit_key": ref.unit_key,
        "locator_type": type(ref.locator).__name__,
        "locator": asdict(ref.locator),
    }


def _plan_metadata(request):
    article = request.plan.article
    return {
        "kind": request.kind.value,
        "action": request.plan.action.value,
        "category_id": request.plan.category_id,
        "target": None if article is None else {
            "article_id": article.article_id,
            "canonical_url": article.canonical_url,
            "series_id": article.series_id,
        },
    }


def _digest(request, items):
    payload = {
        "version": "synthetic-draft-handoff-v1",
        "title": request.title.strip(),
        **_plan_metadata(request),
        "evidence": [
            {
                "reference": _citation(row.item.reference),
                "sha256": sha256(row.item.text.encode("utf-8")).hexdigest(),
                "evidence_kind": row.item.evidence_kind.value,
                "section_role": row.item.section_role.value,
                "rights": asdict(row.item.rights),
            }
            for row in items
        ],
    }
    return sha256(_json(payload).encode("utf-8")).hexdigest()


def _draft_text(draft):
    blocks = []
    for section in draft.sections:
        lines = [f"## {ROLES[section.role]}"]
        for claim in section.claims:
            # Evidence stays visibly quoted. H.2's private preview does not
            # interpret an excerpt as a workflow action or render raw HTML.
            lines.append(f"\nEvidence kind: {claim.evidence_kind.value.replace('_', ' ')}")
            lines.extend(f"> {line}" for line in claim.text.splitlines())
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


@contextmanager
def _editor_connection(database):
    path = Path(database)
    if path.is_symlink() or not path.is_file():
        raise ValueError("The synthetic editor database must already exist as a regular file.")
    path = _private_database(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA trusted_schema = OFF")
        yield db


def _read_existing(db, plan_id, digest):
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'private_draft_handoffs'",
    ).fetchone() is None:
        return None
    row = db.execute(
        """SELECT h.*, r.id AS saved_revision_id, d.id AS saved_draft_id
           FROM private_draft_handoffs h
           LEFT JOIN drafts d ON d.id = h.draft_id
           LEFT JOIN revisions r ON r.draft_id = h.draft_id AND r.revision = h.imported_revision
           WHERE h.plan_id = ?""", (plan_id,),
    ).fetchone()
    if row is None:
        return None
    if row["saved_revision_id"] is None or row["saved_draft_id"] is None:
        return _held("private_store_unavailable")
    if row["request_digest"] != digest:
        return _held("plan_identity_conflict")
    return HandoffResult("reused", row["draft_id"], row["imported_revision"])


def _stage(database, request, draft, digest, content):
    # The H.2 draft, first revision and provenance either all persist or all roll back.
    with _editor_connection(database) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            db.execute(
                """CREATE TABLE IF NOT EXISTS private_draft_handoffs (
                    plan_id TEXT PRIMARY KEY,
                    request_digest TEXT NOT NULL,
                    draft_id INTEGER NOT NULL UNIQUE,
                    imported_revision INTEGER NOT NULL CHECK(imported_revision = 1),
                    provenance TEXT NOT NULL,
                    FOREIGN KEY(draft_id, imported_revision) REFERENCES revisions(draft_id, revision)
                )""",
            )
            result = _read_existing(db, request.plan.proposal_id, digest)
            if result is None:
                title = draft.title.strip()
                draft_id = db.execute(
                    "INSERT INTO drafts (title, content, status, revision) VALUES (?, ?, 'draft', 1)",
                    (title, content),
                ).lastrowid
                db.execute(
                    "INSERT INTO revisions (draft_id, revision, title, content) VALUES (?, 1, ?, ?)",
                    (draft_id, title, content),
                )
                provenance = {
                    **_plan_metadata(request),
                    "provider_version": draft.provider_version,
                    "citations": [
                        {"section_role": section.role.value,
                         "evidence_kind": claim.evidence_kind.value,
                         **_citation(claim.reference)}
                        for section in draft.sections for claim in section.claims
                    ],
                }
                db.execute(
                    "INSERT INTO private_draft_handoffs VALUES (?, ?, ?, 1, ?)",
                    (request.plan.proposal_id, digest, draft_id, _json(provenance)),
                )
                result = HandoffResult("staged", draft_id, 1)
            db.execute("COMMIT")
            return result
        except BaseException:
            db.execute("ROLLBACK")
            raise


def handoff_private_draft(registry, editor_database, request, *, provider=None):
    """Stage a new H.2 synthetic draft with typed private provenance and no approval."""
    if not isinstance(registry, SQLiteRegistry) or not _synthetic(registry.scope):
        return _held("outside_synthetic_scope")
    if not _valid_plan(request):
        return _held("plan_requires_review")
    try:
        with registry._transaction():
            initial = _resolve(registry, request)
            digest = _digest(request, initial)
            with _editor_connection(editor_database) as db:
                existing = _read_existing(db, request.plan.proposal_id, digest)
                if existing is not None:
                    return existing

        items = tuple(row.item for row in initial)
        result = draft_article(DraftRequest(
            request.plan.proposal_id, request.title.strip(), request.kind, items,
            tuple(item.reference for item in items), approved_plan=True,
        ), provider=provider)
        if result.status != "drafted":
            return _held(result.reasons[0] if result.reasons else "draft_requires_review")
        content = _draft_text(result.draft)
        if len(content) > 32_000:
            return _held("editor_content_bounds")

        # Always acquire the registry lock before the editor lock. A concurrent
        # rights or revision update cannot overtake the final check and commit.
        with registry._transaction():
            if _resolve(registry, request) != initial:
                return _held("evidence_changed")
            return _stage(editor_database, request, result.draft, digest, content)
    except (_EvidenceHeld, KeyError):
        return _held("evidence_requires_review")
    except (ValueError, OSError, sqlite3.Error):
        return _held("private_store_unavailable")
