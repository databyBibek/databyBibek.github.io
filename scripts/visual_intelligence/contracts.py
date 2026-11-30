"""Private visual evidence and future local provider boundaries."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, Protocol


class VisualKind(StrEnum):
    PHOTOGRAPH = "photograph"
    SCREENSHOT = "screenshot"
    SCAN = "scan"
    NETWORK_DIAGRAM = "network_diagram"
    INFRASTRUCTURE = "infrastructure"
    EQUIPMENT = "equipment"
    TECHNICAL_DRAWING = "technical_drawing"
    HANDWRITING = "handwriting"
    UNKNOWN = "unknown"


class Representation(StrEnum):
    ORIGINAL = "original_evidence"
    CONCEPTUAL = "conceptual_illustration"
    RECONSTRUCTED = "reconstructed_illustration"
    AI_GENERATED = "ai_generated_illustration"


@dataclass(frozen=True)
class VisualSource:
    provider: str = field(repr=False)
    source_id: str = field(repr=False)
    revision: str = field(repr=False)


@dataclass(frozen=True)
class VisualRights:
    retain_original: bool = False
    process_original: bool = False
    prepare_concept: bool = False


@dataclass(frozen=True)
class Region:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class ImageMetadata:
    format: str
    width: int
    height: int
    mode: str
    encoded_bytes: int
    embedded_metadata_present: bool
    dpi: tuple[float, float] | None


@dataclass(frozen=True)
class OCRWord:
    text: str = field(repr=False)
    region: Region
    confidence: float
    line: tuple[int, int, int] = field(repr=False)


@dataclass(frozen=True)
class OCRResult:
    status: Literal["detected", "no_text_detected", "timeout", "limit", "failed", "unavailable", "not_run"]
    words: tuple[OCRWord, ...] = field(default=(), repr=False)
    provider_version: str = ""


class OCRProvider(Protocol):
    def recognize(self, png: bytes, *, width: int, height: int) -> OCRResult:
        """Read a bounded, metadata-free raster on the local private worker."""


@dataclass(frozen=True)
class VisualObservation:
    description: str = field(repr=False)
    region: Region
    uncertain: bool = True


class VisionProvider(Protocol):
    def observe(self, png: bytes, *, width: int, height: int) -> tuple[VisualObservation, ...]:
        """Future isolated local analysis. This phase invokes no vision model."""


@dataclass(frozen=True)
class SensitiveFinding:
    kind: str
    region: Region = field(repr=False)


@dataclass(frozen=True)
class VisualAnalysis:
    source: VisualSource = field(repr=False)
    kind: VisualKind
    metadata: ImageMetadata = field(repr=False)
    exact_sha256: str = field(repr=False)
    dhash64: int = field(repr=False)
    quality_flags: tuple[str, ...]
    ocr: OCRResult = field(repr=False)
    sensitive_findings: tuple[SensitiveFinding, ...] = field(repr=False)
    advanced_visual_review_required: bool
    version: str
    representation: Representation = Representation.ORIGINAL


@dataclass(frozen=True)
class ConceptDraft:
    """Safe prompt scaffold. It contains no source material or authorization to publish."""

    description: str
    representation: Representation = Representation.CONCEPTUAL
    independent_review_required: bool = True
