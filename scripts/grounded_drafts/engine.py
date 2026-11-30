"""Bounded selection and validation of grounded private drafts."""

import re

from grounded_drafts.contracts import (
    Candidate, ConceptTheme, ConceptualVisualDraft, DraftKind, DraftRequest, DraftResult, EvidenceItem,
    EvidenceKind, EvidenceRef, GroundedClaim, GroundedDraft, GroundedSection, SectionRole, SectionSelection,
    SelectionRequest, VisualIntent,
)
from private_library.contracts import (
    DocumentLines, DocumentSection, ImageRegion, Page, Rights, SheetRange, Slide, StructuredField,
    TextSpan, TimeRange,
)
from visual_intelligence.contracts import VisualRights


MAX_CANDIDATES = 64
MAX_EXCERPT = 2_000
MAX_EVIDENCE_CHARS = 32_000
MAX_CLAIMS = 24
CONCEPTS = {
    ConceptTheme.ABSTRACT_WORKFLOW: (
        "Draw three fictional process stages with anonymous labels and arrows on a neutral background.",
        "Conceptual illustration of three generic process stages.",
        "Three boxes connected left to right by arrows.",
    ),
    ConceptTheme.GENERIC_EQUIPMENT: (
        "Draw an anonymous equipment silhouette with fictional geometry and plain controls.",
        "Conceptual illustration of generic equipment.",
        "A plain equipment silhouette with anonymous controls.",
    ),
    ConceptTheme.FICTIONAL_NETWORK: (
        "Draw a fictional linear flow between three abstract roles using generic labels and plain arrows.",
        "Conceptual illustration of a fictional network flow.",
        "Three abstract roles arranged in a line with connecting arrows.",
    ),
}


def _positive(*values):
    return all(type(value) is int and value >= 1 for value in values)


def _nonnegative(*values):
    return all(type(value) is int and value >= 0 for value in values)


def _bounded_text(value, limit):
    return isinstance(value, str) and 1 <= len(value) <= limit and bool(value.strip()) and "\x00" not in value


def _valid_location(location):
    match location:
        case Page(number):
            return _positive(number)
        case Slide(number, shape):
            return _positive(number) and _nonnegative(shape)
        case DocumentSection(section, block):
            return _positive(section, block)
        case DocumentLines(first, last):
            return _positive(first, last) and first <= last
        case TextSpan(start, end) | TimeRange(start, end):
            return _nonnegative(start, end) and start < end
        case ImageRegion(x, y, width, height):
            return _nonnegative(x, y) and _positive(width, height)
        case SheetRange(sheet, address):
            return _bounded_text(sheet, 256) and isinstance(address, str) and bool(
                re.fullmatch(r"[A-Z]{1,4}[1-9][0-9]{0,7}(?::[A-Z]{1,4}[1-9][0-9]{0,7})?", address)
            )
        case StructuredField(path):
            return isinstance(path, tuple) and 1 <= len(path) <= 32 and all(
                _bounded_text(part, 256) or _nonnegative(part) for part in path
            )
        case _:
            return False


def _valid_ref(ref):
    return (
        isinstance(ref, EvidenceRef)
        and all(_bounded_text(value, 512) for value in (ref.source_id, ref.revision, ref.unit_key))
        and _valid_location(ref.locator)
    )


def _identity(ref):
    return ref.source_id, ref.revision, ref.unit_key


def _eligible(item):
    return (
        isinstance(item, EvidenceItem)
        and item.synthetic is True
        and item.approved_for_drafting is True
        and isinstance(item.rights, Rights)
        and item.rights.processing is True
        and item.rights.permits_processing
        and item.quality == "usable"
        and isinstance(item.evidence_kind, EvidenceKind)
        and isinstance(item.section_role, SectionRole)
        and _valid_ref(item.reference)
        and _bounded_text(item.text, MAX_EXCERPT)
    )


def _held(reason):
    return DraftResult("held", reasons=(reason,))


class ExtractiveDraftProvider:
    """Deterministic baseline that keeps explicit requirements before optional excerpts."""

    version = "extractive-selection-v1"

    def select(self, request: SelectionRequest):
        first = set(request.required_keys)
        priority = sorted(request.candidates, key=lambda candidate: candidate.key not in first)
        selected = {candidate.key for candidate in priority[:MAX_CLAIMS]}
        return tuple(
            SectionSelection(role, keys)
            for role in SectionRole
            if (keys := tuple(candidate.key for candidate in request.candidates
                             if candidate.section_role == role and candidate.key in selected))
        )


def _visual(intent, selected):
    if not isinstance(intent, VisualIntent) or not isinstance(intent.theme, ConceptTheme):
        return None
    if not isinstance(intent.rights, VisualRights) or any(value is not True for value in (
        intent.rights.retain_original, intent.rights.process_original, intent.rights.prepare_concept,
    )):
        return None
    refs = intent.references
    if (not isinstance(refs, tuple) or not 1 <= len(refs) <= MAX_CLAIMS
            or any(not _valid_ref(ref) for ref in refs)
            or len(set(map(_identity, refs))) != len(refs)
            or any(ref not in selected for ref in refs)):
        return None
    description, caption, alt = CONCEPTS[intent.theme]
    return ConceptualVisualDraft(description, caption, alt, refs)


def draft_article(request: DraftRequest, *, provider=None):
    """Assemble a private draft or hold the complete request with a fixed reason code."""
    if (not isinstance(request, DraftRequest) or request.approved_plan is not True
            or not isinstance(request.kind, DraftKind)
            or not _bounded_text(request.plan_id, 512)
            or not _bounded_text(request.title, 240) or any(c in request.title for c in "\r\n")):
        return _held("plan_requires_review")
    items = request.evidence
    if not isinstance(items, tuple) or not 1 <= len(items) <= MAX_CANDIDATES:
        return _held("evidence_bounds")
    if any(not _eligible(item) for item in items):
        return _held("evidence_requires_review")
    if sum(len(item.text) for item in items) > MAX_EVIDENCE_CHARS:
        return _held("evidence_bounds")
    refs = {item.reference: index for index, item in enumerate(items)}
    if len({_identity(item.reference) for item in items}) != len(items):
        return _held("ambiguous_evidence_identity")

    required = request.required_refs
    if (not isinstance(required, tuple) or len(required) > MAX_CLAIMS
            or any(not _valid_ref(ref) or ref not in refs for ref in required)
            or len(set(required)) != len(required)):
        return _held("missing_required_evidence")

    # The provider receives ephemeral keys and reviewed excerpts. Source provenance
    # and editorial title remain on the assembly side.
    selector = provider if provider is not None else ExtractiveDraftProvider()
    try:
        version = selector.version
        if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", version):
            return _held("invalid_provider_version")
        choice = selector.select(SelectionRequest(
            tuple(Candidate(index, item.text, item.evidence_kind, item.section_role)
                  for index, item in enumerate(items)),
            tuple(refs[ref] for ref in required),
        ))
    except Exception:
        return _held("provider_failed")

    if not isinstance(choice, tuple) or not 1 <= len(choice) <= len(SectionRole):
        return _held("invalid_provider_selection")
    used, roles = set(), set()
    sections = []
    for section in choice:
        if (not isinstance(section, SectionSelection) or not isinstance(section.role, SectionRole)
                or section.role in roles or not isinstance(section.keys, tuple)
                or not 1 <= len(section.keys) <= MAX_CLAIMS - len(used)):
            return _held("invalid_provider_selection")
        roles.add(section.role)
        claims = []
        for key in section.keys:
            if (type(key) is not int or not 0 <= key < len(items) or key in used
                    or items[key].section_role != section.role):
                return _held("invalid_provider_selection")
            used.add(key)
            item = items[key]
            claims.append(GroundedClaim(item.text, item.reference, item.evidence_kind))
        sections.append(GroundedSection(section.role, tuple(claims)))

    if any(refs[ref] not in used for ref in required):
        return _held("missing_required_evidence")
    if request.kind == DraftKind.TUTORIAL and SectionRole.PROCEDURE not in roles:
        return _held("missing_procedure_evidence")
    if request.kind == DraftKind.CASE_STUDY and not any(
        items[key].evidence_kind == EvidenceKind.DOCUMENTED_EXPERIENCE
        and items[key].section_role == SectionRole.OBSERVATION for key in used
    ):
        return _held("missing_documented_experience")

    visual = None
    if request.visual is not None:
        visual = _visual(request.visual, {items[key].reference for key in used})
        if visual is None:
            return _held("visual_requires_review")
    return DraftResult("drafted", GroundedDraft(
        request.plan_id, request.title, request.kind, tuple(sections), version, visual,
    ))
