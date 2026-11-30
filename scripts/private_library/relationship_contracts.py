"""Private relationship references and evidence shared by registry implementations."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Ref:
    kind: Literal["source", "revision", "unit", "collection", "publication", "series"]
    identifier: str
    revision: str = ""
    unit_key: str = ""


@dataclass(frozen=True)
class Evidence:
    method: str
    references: tuple[Ref, ...]
    note: str = ""


@dataclass(frozen=True)
class Review:
    status: str
    happened_at: int
    evidence: Evidence


@dataclass(frozen=True)
class Relationship:
    id: str
    kind: str
    left: Ref
    right: Ref
    algorithm_version: str
    created_at: int
    confidence: float | None
    reviews: tuple[Review, ...]

    @property
    def status(self):
        return self.reviews[-1].status


@dataclass(frozen=True)
class Assessment:
    disposition: str
    relationship_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Collection:
    ref: Ref
    label: str
    kind: str
    created_at: int


@dataclass(frozen=True)
class ArticleProposal:
    id: str
    action: str
    origin: Ref
    target: Ref | None
    evidence: Evidence
    created_at: int


@dataclass(frozen=True)
class ClassificationReview:
    status: str
    category_id: str | None
    taxonomy_version: int
    classifier_version: str
    evidence: Evidence
    happened_at: int
