"""Private, deterministic editorial planning over reviewed evidence."""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from private_library.contracts import Location, Rights


class Action(str, Enum):
    CREATE = "create"
    REVISE = "revise"
    EXTEND_SERIES = "extend_series"
    HOLD = "hold"
    SKIP = "skip"


class Finding(str, Enum):
    NEW = "new"
    COMPLEMENT = "complement"
    CORRECTION = "correction"
    DUPLICATE = "duplicate"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class Evidence:
    source_id: str
    revision_id: str
    unit_id: str
    locator: Location
    reviewed: bool
    rights: Rights


@dataclass(frozen=True)
class Article:
    article_id: str
    canonical_url: str
    series_id: str | None = None


class ArticleIndex(Protocol):
    def find(self, article_id: str) -> Article | None: ...


@dataclass(frozen=True)
class Proposal:
    proposal_id: str
    finding: Finding
    evidence: tuple[Evidence, ...]
    article_id: str | None = None
    prerequisites: tuple[str, ...] = ()
    category_id: str | None = None


@dataclass(frozen=True)
class Plan:
    proposal_id: str
    action: Action
    reason: str
    evidence: tuple[Evidence, ...] = ()
    article: Article | None = None
    category_id: str | None = None


def _plan(proposal: Proposal, index: ArticleIndex) -> Plan:
    if not proposal.evidence or any(
        not (item.reviewed is True and item.rights.permits_processing and item.source_id
             and item.revision_id and item.unit_id and item.locator)
        for item in proposal.evidence
    ):
        return Plan(proposal.proposal_id, Action.HOLD, "evidence_requires_review")

    if proposal.finding == Finding.DUPLICATE:
        return Plan(proposal.proposal_id, Action.SKIP, "reviewed_duplicate")
    if proposal.finding == Finding.NEW and proposal.article_id is None:
        return Plan(proposal.proposal_id, Action.CREATE, "reviewed_novelty",
                    proposal.evidence, category_id=proposal.category_id)
    if proposal.finding in (Finding.CORRECTION, Finding.COMPLEMENT) and proposal.article_id:
        article = index.find(proposal.article_id)
        if (article and article.article_id == proposal.article_id
                and article.canonical_url.startswith("/")
                and not article.canonical_url.startswith("//")):
            if proposal.finding == Finding.CORRECTION:
                return Plan(proposal.proposal_id, Action.REVISE, "reviewed_correction",
                            proposal.evidence, article, proposal.category_id)
            if article.series_id:
                return Plan(proposal.proposal_id, Action.EXTEND_SERIES, "reviewed_complement",
                            proposal.evidence, article, proposal.category_id)
    return Plan(proposal.proposal_id, Action.HOLD, "scope_or_target_requires_review")


def plan_editorial(proposals: tuple[Proposal, ...], index: ArticleIndex) -> tuple[Plan, ...]:
    """Return stable prerequisite-first plans. Missing and cyclic dependencies hold."""
    pending = {proposal.proposal_id: proposal for proposal in proposals}
    if len(pending) != len(proposals) or "" in pending:
        raise ValueError("proposal IDs must be unique and nonempty")
    completed: dict[str, Plan] = {}
    while pending:
        ready = sorted(
            key for key, proposal in pending.items()
            if all(dependency in completed for dependency in proposal.prerequisites)
        )
        if not ready:
            for key in sorted(pending):
                completed[key] = Plan(key, Action.HOLD, "unresolved_prerequisite")
            break
        for key in ready:
            proposal = pending.pop(key)
            if any(completed[dependency].action == Action.HOLD
                   for dependency in proposal.prerequisites):
                completed[key] = Plan(key, Action.HOLD, "prerequisite_on_hold")
            else:
                completed[key] = _plan(proposal, index)
    return tuple(completed.values())
