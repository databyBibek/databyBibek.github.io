"""Private document renditions. Nothing in this contract publishes evidence."""

from dataclasses import dataclass
from typing import Protocol


VERSION = "c4-document-v1"


@dataclass(frozen=True)
class Source:
    provider: str
    identifier: str
    revision: str


@dataclass(frozen=True)
class Page:
    number: int


@dataclass(frozen=True)
class Section:
    section: int
    block: int


@dataclass(frozen=True)
class Slide:
    number: int
    shape: int = 0


@dataclass(frozen=True)
class Range:
    sheet: str
    a1: str


@dataclass(frozen=True)
class Lines:
    first: int
    last: int


@dataclass(frozen=True)
class Field:
    path: tuple[str | int, ...]


@dataclass(frozen=True)
class Cell:
    address: str
    value: str
    formula: str | None = None


@dataclass(frozen=True)
class Block:
    kind: str
    location: Page | Section | Slide | Range | Lines | Field
    text: str = ""
    rows: tuple[tuple[str, ...], ...] = ()
    cells: tuple[Cell, ...] = ()
    level: int | None = None


@dataclass(frozen=True)
class Document:
    source: Source
    format: str
    blocks: tuple[Block, ...]
    review: frozenset[str] = frozenset()
    exact_sha256: str | None = None
    extractor_version: str = VERSION


class ExtractionError(ValueError):
    """Only fixed reason codes cross the extraction boundary."""


@dataclass(frozen=True)
class Sheet:
    name: str
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class SlidesSnapshot:
    source: Source
    slides: tuple[tuple[Block, ...], ...]
    has_media: bool = False


@dataclass(frozen=True)
class SheetsSnapshot:
    source: Source
    sheets: tuple[Sheet, ...]


class SheetsReader(Protocol):
    def read(self, expected: Source) -> SheetsSnapshot:
        """Return a scoped snapshot and confirm its upstream revision."""


class SlidesReader(Protocol):
    def read(self, expected: Source) -> SlidesSnapshot:
        """Return a scoped snapshot and confirm its upstream revision."""
