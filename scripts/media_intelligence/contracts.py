"""Private, versioned source and evidence interfaces. No network providers are registered."""

from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class SourceRevision:
    source_id: str
    revision: str


@dataclass(frozen=True)
class TimeSpan:
    """Half-open millisecond interval relative to the source's playback start."""

    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class Stream:
    index: int
    kind: str
    codec: str
    width: int | None = None
    height: int | None = None
    sample_rate: int | None = None
    channels: int | None = None
    timing: TimeSpan | None = None


@dataclass(frozen=True)
class MediaInfo:
    source: SourceRevision
    container: str
    duration_ms: int
    streams: tuple[Stream, ...]
    sha256: str


@dataclass(frozen=True)
class AudioChunk:
    source: SourceRevision
    stream_index: int
    seek_window: TimeSpan
    sample_count: int
    wav: bytes


@dataclass(frozen=True)
class RepresentativeFrame:
    source: SourceRevision
    stream_index: int
    seek_anchor_ms: int
    png: bytes


@dataclass(frozen=True)
class ProviderUtterance:
    """Provider-reported timestamps relative to the supplied PCM chunk."""

    span: TimeSpan
    text: str
    confidence: float | None = None


class LocalTranscriber(Protocol):
    def transcribe(self, wav: bytes) -> tuple[ProviderUtterance, ...]:
        """Use a separately verified offline runtime. Preserve uncertain observations."""


@dataclass(frozen=True)
class TranscriptSegment:
    source: SourceRevision
    stream_index: int
    span: TimeSpan
    text: str
    confidence: float | None
    requires_review: Literal[True] = True
