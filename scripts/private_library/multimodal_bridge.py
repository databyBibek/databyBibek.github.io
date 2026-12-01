"""Convert extracted private visual and audio evidence into leased registry units."""

from collections import defaultdict
import math

from media_intelligence.contracts import MediaInfo, SourceRevision, TranscriptSegment
from private_library.contracts import Extraction, ImageRegion, KnowledgeUnit, Lease, TimeRange
from visual_intelligence.contracts import Representation, VisualAnalysis


def project_image(lease: Lease, analysis: VisualAnalysis) -> Extraction:
    source = analysis.source
    if (source.provider, source.source_id, source.revision) != (
        lease.identity.provider, lease.identity.file_id, lease.revision
    ) or analysis.representation != Representation.ORIGINAL:
        raise ValueError("image_lease_mismatch")
    words = analysis.ocr.words
    if analysis.ocr.status != "detected" or not 0 < len(words) <= 2000:
        raise ValueError("image_evidence_requires_review")
    lines = defaultdict(list)
    for word in words:
        region = word.region
        if (min(region.x, region.y) < 0 or min(region.width, region.height) < 1
                or region.x + region.width > analysis.metadata.width
                or region.y + region.height > analysis.metadata.height
                or not 0 <= word.confidence <= 100 or not word.text.strip()):
            raise ValueError("invalid_image_evidence")
        lines[word.line].append(word)
    units = []
    for line in sorted(lines):
        entries = sorted(lines[line], key=lambda item: (item.region.x, item.region.y))
        x = min(item.region.x for item in entries)
        y = min(item.region.y for item in entries)
        right = max(item.region.x + item.region.width for item in entries)
        bottom = max(item.region.y + item.region.height for item in entries)
        uncertain = (analysis.advanced_visual_review_required or analysis.sensitive_findings
                     or analysis.quality_flags or any(item.confidence < 75 for item in entries))
        key = "ocr:" + ":".join(map(str, line))
        units.append(KnowledgeUnit(key, " ".join(item.text for item in entries),
                                   ImageRegion(x, y, right - x, bottom - y),
                                   "uncertain" if uncertain else "usable"))
    return Extraction(lease.identity, lease.revision, f"{analysis.version}+registry-ocr-v1",
                      tuple(units), analysis.exact_sha256)


def project_transcript(lease: Lease, media: MediaInfo,
                       segments: tuple[TranscriptSegment, ...]) -> Extraction:
    source = SourceRevision(lease.source_id, lease.revision)
    if media.source != source:
        raise ValueError("media_lease_mismatch")
    if not 0 < len(segments) <= 1000:
        raise ValueError("transcript_requires_review")
    streams = {stream.index for stream in media.streams if stream.kind == "audio"}
    units = []
    seen = set()
    for segment in segments:
        start, end = segment.span.start_ms, segment.span.end_ms
        if (segment.source != source or segment.stream_index not in streams
                or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= media.duration_ms or not segment.text.strip()
                or len(segment.text) > 4000 or segment.requires_review is not True
                or (segment.confidence is not None
                    and (type(segment.confidence) not in (int, float)
                         or not math.isfinite(segment.confidence) or not 0 <= segment.confidence <= 1))):
            raise ValueError("invalid_transcript_evidence")
        key = f"transcript:{segment.stream_index}:{start}:{end}"
        if key in seen:
            raise ValueError("ambiguous_transcript_location")
        seen.add(key)
        units.append(KnowledgeUnit(key, segment.text, TimeRange(start, end), "uncertain"))
    return Extraction(lease.identity, lease.revision, "registry-transcript-v1",
                      tuple(sorted(units, key=lambda unit: (unit.location.start_ms, unit.key))), media.sha256)
