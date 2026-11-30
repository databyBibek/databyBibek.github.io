"""Immutable private values for the Phase E draft and Phase F review boundary."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, Protocol

from private_library.contracts import Location, Rights
from visual_intelligence.contracts import Representation, VisualRights


class DraftKind(StrEnum):
    ARTICLE = "article"
    TUTORIAL = "tutorial"
    CASE_STUDY = "professional_case_study"


class EvidenceKind(StrEnum):
    REFERENCE = "reference"
    LEARNING = "learning"
    RESEARCH = "research"
    PROPOSED = "proposed_work"
    EXPERIMENT = "experiment"
    DOCUMENTED_EXPERIENCE = "documented_experience"


class SectionRole(StrEnum):
    CONTEXT = "context"
    PROCEDURE = "procedure"
    OBSERVATION = "observation"
    LIMITATIONS = "limitations"


class ConceptTheme(StrEnum):
    ABSTRACT_WORKFLOW = "abstract_workflow"
    GENERIC_EQUIPMENT = "generic_equipment"
    FICTIONAL_NETWORK = "fictional_network"


@dataclass(frozen=True)
class EvidenceRef:
    source_id: str = field(repr=False)
    revision: str = field(repr=False)
    unit_key: str = field(repr=False)
    locator: Location = field(repr=False)


@dataclass(frozen=True)
class EvidenceItem:
    reference: EvidenceRef = field(repr=False)
    text: str = field(repr=False)
    evidence_kind: EvidenceKind
    section_role: SectionRole
    rights: Rights = field(repr=False)
    quality: Literal["usable", "uncertain", "conflicting"] = "uncertain"
    approved_for_drafting: bool = False
    synthetic: bool = False


@dataclass(frozen=True)
class VisualIntent:
    theme: ConceptTheme
    references: tuple[EvidenceRef, ...] = field(repr=False)
    rights: VisualRights = field(repr=False)


@dataclass(frozen=True)
class DraftRequest:
    plan_id: str = field(repr=False)
    title: str = field(repr=False)
    kind: DraftKind
    evidence: tuple[EvidenceItem, ...] = field(repr=False)
    required_refs: tuple[EvidenceRef, ...] = field(default=(), repr=False)
    visual: VisualIntent | None = field(default=None, repr=False)
    approved_plan: bool = False


@dataclass(frozen=True)
class Candidate:
    key: int
    excerpt: str = field(repr=False)
    evidence_kind: EvidenceKind
    section_role: SectionRole


@dataclass(frozen=True)
class SelectionRequest:
    candidates: tuple[Candidate, ...] = field(repr=False)
    required_keys: tuple[int, ...]


@dataclass(frozen=True)
class SectionSelection:
    role: SectionRole
    keys: tuple[int, ...]


class DraftProvider(Protocol):
    version: str

    def select(self, request: SelectionRequest) -> tuple[SectionSelection, ...]:
        """Choose excerpts in a reviewed local worker. Never return generated prose."""


@dataclass(frozen=True)
class GroundedClaim:
    text: str = field(repr=False)
    reference: EvidenceRef = field(repr=False)
    evidence_kind: EvidenceKind


@dataclass(frozen=True)
class GroundedSection:
    role: SectionRole
    claims: tuple[GroundedClaim, ...] = field(repr=False)


@dataclass(frozen=True)
class ConceptualVisualDraft:
    description: str
    caption: str
    alt_text: str
    references: tuple[EvidenceRef, ...] = field(repr=False)
    representation: Representation = field(default=Representation.CONCEPTUAL, init=False)
    independent_review_required: bool = field(default=True, init=False)


@dataclass(frozen=True)
class GroundedDraft:
    plan_id: str = field(repr=False)
    title: str = field(repr=False)
    kind: DraftKind
    sections: tuple[GroundedSection, ...] = field(repr=False)
    provider_version: str = field(repr=False)
    visual: ConceptualVisualDraft | None = field(default=None, repr=False)
    independent_review_required: bool = field(default=True, init=False)
    status: Literal["private_review"] = field(default="private_review", init=False)


@dataclass(frozen=True)
class DraftResult:
    status: Literal["drafted", "held"]
    draft: GroundedDraft | None = field(default=None, repr=False)
    reasons: tuple[str, ...] = ()
