"""Private intake and extraction boundaries. No provider calls belong here."""

from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class SourceIdentity:
    provider: str
    file_id: str


@dataclass(frozen=True)
class Observation:
    identity: SourceIdentity
    revision: str
    mime_type: str
    created_at: str | None = None
    modified_at: str | None = None
    exact_sha256: str | None = None


@dataclass(frozen=True)
class Unavailable:
    identity: SourceIdentity
    state: Literal["deleted", "inaccessible"]


@dataclass(frozen=True)
class DiscoverySnapshot:
    scope: str
    observed_at: int
    complete: bool
    observations: tuple[Observation, ...]
    unavailable: tuple[Unavailable, ...] = ()


class DiscoveryProvider(Protocol):
    def discover(self) -> DiscoverySnapshot:
        """Return a scoped metadata snapshot using only read operations."""


@dataclass(frozen=True)
class Rights:
    ownership: Literal["unknown", "owned", "licensed", "authorized"] = "unknown"
    sensitivity: Literal["unknown", "public", "internal", "restricted"] = "unknown"
    processing: bool = False
    publication: Literal["unknown", "denied", "authorized"] = "unknown"

    @property
    def permits_processing(self):
        return (
            self.processing
            and self.ownership in ("owned", "licensed", "authorized")
            and self.sensitivity in ("public", "internal")
        )


@dataclass(frozen=True)
class TextSpan:
    start: int
    end: int


@dataclass(frozen=True)
class Page:
    number: int


@dataclass(frozen=True)
class SheetRange:
    sheet: str
    a1_range: str


@dataclass(frozen=True)
class Slide:
    number: int
    shape: int = 0


@dataclass(frozen=True)
class DocumentSection:
    section: int
    block: int


@dataclass(frozen=True)
class DocumentLines:
    first: int
    last: int


@dataclass(frozen=True)
class StructuredField:
    path: tuple[str | int, ...]


@dataclass(frozen=True)
class ImageRegion:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class TimeRange:
    start_ms: int
    end_ms: int


Location = (
    TextSpan | Page | SheetRange | Slide | ImageRegion | TimeRange
    | DocumentSection | DocumentLines | StructuredField
)


@dataclass(frozen=True)
class KnowledgeUnit:
    key: str
    text: str
    location: Location
    quality: Literal["usable", "uncertain"] = "usable"


@dataclass(frozen=True)
class Extraction:
    identity: SourceIdentity
    revision: str
    extractor_version: str
    units: tuple[KnowledgeUnit, ...]
    exact_sha256: str | None = None


@dataclass(frozen=True)
class IntakeOutcome:
    source_id: str
    revision: str
    change: Literal["new", "modified", "unchanged", "missing", "deleted", "inaccessible"]
    status: str


@dataclass(frozen=True)
class Lease:
    source_id: str
    identity: SourceIdentity
    revision: str
    token: str
    expires_at: int


@dataclass(frozen=True)
class RevisionState:
    identity: SourceIdentity
    revision: str
    mime_type: str
    created_at: str | None
    modified_at: str | None
    exact_sha256: str | None
    availability: str
    current: bool
    status: str
    rights: Rights
    duplicate_of: tuple[str, str] | None
    extractor_version: str | None


@dataclass(frozen=True)
class StoredUnit:
    unit: KnowledgeUnit
    classification_status: str
    taxonomy_version: int | None


class Extractor(Protocol):
    mime_types: frozenset[str]

    def extract(self, lease: Lease) -> Extraction:
        """Read authorized content and verify the leased provider revision."""


class KnowledgeRegistry(Protocol):
    def reconcile(self, snapshot: DiscoverySnapshot) -> tuple[IntakeOutcome, ...]: ...
    def set_rights(self, source_id: str, revision: str, rights: Rights) -> None: ...
    def claim(self, source_id: str, *, lease_seconds: int = 300, retry_failed: bool = False) -> Lease | None: ...
    def complete(self, lease: Lease, extraction: Extraction) -> str: ...
    def fail(self, lease: Lease, reason: Literal["read_failed", "extract_failed", "revision_changed"]) -> None: ...
    def get_revision(self, source_id: str, revision: str) -> RevisionState: ...
    def read_units(self, source_id: str, revision: str) -> tuple[StoredUnit, ...]: ...
    def history(self, source_id: str, revision: str) -> tuple[tuple[int, str], ...]: ...
