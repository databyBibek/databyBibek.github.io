"""Offline bounded FFprobe and FFmpeg processing for authorized bytes."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from decimal import Decimal, DecimalException, ROUND_CEILING, ROUND_FLOOR
from hashlib import sha256
from io import BytesIO
import json
import math
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

from media_intelligence.contracts import (
    AudioChunk, LocalTranscriber, MediaInfo, ProviderUtterance, RepresentativeFrame, SourceRevision, Stream,
    TimeSpan, TranscriptSegment,
)


VERSION = "ffmpeg-c6-v1"
PCM_RATE = 16_000
LIMITER = Path(__file__).with_name("_limited_exec.py")
MAX_PROBE_BYTES = 64 * 1024
MAX_STREAMS = 8
MAX_PIXELS = 4096 * 2160
MOV_BRANDS = {b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42",
              b"M4A ", b"M4V ", b"avc1", b"qt  "}


class MediaRejected(ValueError):
    """A fixed error code suitable for aggregate diagnostics without media details."""


class MediaDependencyError(RuntimeError):
    """An approved local executable is unavailable."""


@dataclass(frozen=True)
class Limits:
    input_bytes: int = 32 * 1024 * 1024
    duration_ms: int = 900_000
    wall_seconds: int = 15
    cpu_seconds: int = 10
    memory_bytes: int = 1024 * 1024 * 1024
    audio_chunk_ms: int = 30_000
    frames: int = 4
    frame_edge: int = 640

    def __post_init__(self):
        caps = Limits.__dataclass_fields__
        for key, value in asdict(self).items():
            if type(value) is not int or not 1 <= value <= caps[key].default:
                raise ValueError("invalid_media_limits")
        if math.ceil(self.duration_ms / self.audio_chunk_ms) > 120:
            raise ValueError("too_many_audio_steps")


@dataclass(frozen=True)
class Step:
    key: str
    kind: str
    stream_index: int
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class Checkpoint:
    """Commit each artifact and its checkpoint together in approved private storage."""

    source: SourceRevision
    sha256: str
    plan_sha256: str
    completed: tuple[str, ...] = ()


@dataclass(frozen=True)
class Progress:
    artifact: AudioChunk | RepresentativeFrame
    checkpoint: Checkpoint


def _container(data):
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data.startswith(b"fLaC"):
        return "flac"
    if data.startswith(b"OggS"):
        return "ogg"
    if data.startswith(b"ID3") or (
        len(data) >= 4 and data[0] == 0xff and data[1] & 0xe0 == 0xe0
        and data[1] & 0x06 and data[2] & 0xf0 not in (0, 0xf0)
    ):
        return "mp3"
    size = int.from_bytes(data[:4], "big")
    if (data[4:8] == b"ftyp" and 16 <= size <= min(4096, len(data))
            and data[8:12] in MOV_BRANDS):
        return "mov"
    if data.startswith(b"\x1a\x45\xdf\xa3") and any(
        marker in data[:4096] for marker in (b"\x42\x82\x84webm", b"\x42\x82\x88matroska")
    ):
        return "matroska"
    raise MediaRejected("unsupported_container")


def _seconds_to_ms(value, *, ending=True):
    try:
        seconds = Decimal(str(value))
        if not seconds.is_finite() or abs(seconds) > 86_400:
            raise ValueError
        rounding = ROUND_CEILING if ending else ROUND_FLOOR
        return int((seconds * 1000).to_integral_value(rounding=rounding))
    except (ValueError, DecimalException):
        raise MediaRejected("invalid_media_timing") from None


def _timing(payload, duration, origin):
    if payload.get("duration") in (None, "N/A"):
        return None
    start = _seconds_to_ms(payload.get("start_time", 0), ending=False) - origin
    end = start + _seconds_to_ms(payload["duration"])
    if end <= 0 or start >= duration or end <= start:
        raise MediaRejected("invalid_stream_timing")
    return TimeSpan(max(0, start), min(duration, end))


def _parse_info(probe, source, container, fingerprint, limits):
    try:
        payload = json.loads(probe)
        format_info = payload["format"]
        duration = _seconds_to_ms(format_info["duration"])
        origin = _seconds_to_ms(format_info.get("start_time", 0), ending=False)
        if not 0 < duration <= limits.duration_ms:
            raise MediaRejected("media_duration_limit")
        raw_streams = payload["streams"]
        if not isinstance(raw_streams, list) or len(raw_streams) > MAX_STREAMS:
            raise MediaRejected("media_stream_limit")
        streams = []
        seen = set()
        for row in raw_streams:
            index, kind, codec = row["index"], row["codec_type"], row.get("codec_name", "")
            if type(index) is not int or index < 0 or index in seen:
                raise MediaRejected("invalid_stream")
            seen.add(index)
            if kind not in ("audio", "video") or row.get("disposition", {}).get("attached_pic"):
                continue
            if not codec or len(codec) > 40 or not codec.replace("_", "").isalnum():
                raise MediaRejected("unknown_codec")
            timing = _timing(row, duration, origin)
            if kind == "video":
                width, height = row["width"], row["height"]
                if (type(width) is not int or type(height) is not int
                        or not 1 <= width <= 4096 or not 1 <= height <= 4096
                        or width * height > MAX_PIXELS):
                    raise MediaRejected("video_dimension_limit")
                streams.append(Stream(index, kind, codec, width=width, height=height, timing=timing))
            else:
                rate, channels = int(row["sample_rate"]), row["channels"]
                if not 1 <= rate <= 192_000 or type(channels) is not int or not 1 <= channels <= 8:
                    raise MediaRejected("audio_stream_limit")
                streams.append(Stream(index, kind, codec, sample_rate=rate, channels=channels, timing=timing))
        if not streams:
            raise MediaRejected("no_audiovisual_stream")
        return MediaInfo(source, container, duration, tuple(streams), fingerprint)
    except MediaRejected:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        raise MediaRejected("invalid_probe_output") from None


def _run(binary, arguments, directory, limits, output_limit, *, capture=False):
    try:
        with (directory / "probe-output").open("w+b") as sink:
            completed = subprocess.run(
                [sys.executable, "-I", str(LIMITER), str(limits.memory_bytes), str(limits.cpu_seconds),
                 str(output_limit), binary, *arguments],
                cwd=directory, stdin=subprocess.DEVNULL, stdout=sink if capture else subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, env={"PATH": os.defpath, "LANG": "C", "OMP_NUM_THREADS": "1"},
                timeout=limits.wall_seconds, check=False,
            )
            if completed.returncode != 0:
                raise MediaRejected("media_decode_failed_or_limited")
            if capture:
                sink.seek(0)
                return sink.read(output_limit)
    except subprocess.TimeoutExpired:
        raise MediaRejected("media_wall_time_limit") from None
    except OSError:
        raise MediaRejected("media_worker_unavailable") from None


def _input_options(container):
    options = ["-protocol_whitelist", "file", "-f", container,
               "-probesize", "1048576", "-analyzeduration", "3000000", "-max_streams", str(MAX_STREAMS)]
    if container == "mov":
        options += ["-enable_drefs", "0", "-use_absolute_path", "0"]
    return options


def _seconds(milliseconds):
    return f"{milliseconds // 1000}.{milliseconds % 1000:03}"


def _plan(info, limits):
    steps = []
    for kind in ("audio", "video"):
        stream = next((entry for entry in info.streams if entry.kind == kind), None)
        if stream is None:
            continue
        span = stream.timing or TimeSpan(0, info.duration_ms)
        if kind == "audio":
            for start in range(span.start_ms, span.end_ms, limits.audio_chunk_ms):
                steps.append(Step(f"audio-{stream.index}-{start}", kind, stream.index, start,
                                  min(start + limits.audio_chunk_ms, span.end_ms)))
        else:
            width = span.end_ms - span.start_ms
            count = min(limits.frames, max(1, width // 250))
            for index in range(count):
                start = span.start_ms + width * (2 * index + 1) // (2 * count)
                steps.append(Step(f"frame-{stream.index}-{start}", kind, stream.index, start, start + 1))
    return tuple(steps)



def _png_without_metadata(data):
    # FFmpeg outputs RGB. Retain only chunks required to decode the frame.
    signature = b"\x89PNG\r\n\x1a\n"
    if not data.startswith(signature):
        raise MediaRejected("invalid_frame_output")
    output = bytearray(signature)
    offset = len(signature)
    has_pixels = False
    while offset + 12 <= len(data):
        size = int.from_bytes(data[offset:offset + 4], "big")
        kind = data[offset + 4:offset + 8]
        end = offset + size + 12
        if end > len(data) or (offset == len(signature) and (kind != b"IHDR" or size != 13)):
            break
        if kind in (b"IHDR", b"IDAT", b"IEND"):
            output.extend(data[offset:end])
        has_pixels |= kind == b"IDAT"
        if kind == b"IEND":
            if size == 0 and end == len(data) and has_pixels:
                return bytes(output)
            break
        offset = end
    raise MediaRejected("invalid_frame_output")


class MediaSession:
    def __init__(self, info, directory, limits, encoder):
        self.info = info
        self._directory = directory
        self._limits = limits
        self._encoder = encoder
        self.steps = _plan(info, limits)
        plan = json.dumps([VERSION, asdict(limits), [asdict(step) for step in self.steps]], sort_keys=True)
        self.checkpoint = Checkpoint(info.source, info.sha256, sha256(plan.encode()).hexdigest())

    def process(self, checkpoint=None) -> Iterator[Progress]:
        state = checkpoint if checkpoint is not None else self.checkpoint
        if not isinstance(state, Checkpoint):
            raise MediaRejected("invalid_media_checkpoint")
        if replace(state, completed=()) != self.checkpoint:
            raise MediaRejected("media_checkpoint_mismatch")
        expected = tuple(step.key for step in self.steps)
        if state.completed != expected[:len(state.completed)]:
            raise MediaRejected("invalid_media_checkpoint")
        for step in self.steps[len(state.completed):]:
            artifact = self._extract(step)
            state = replace(state, completed=state.completed + (step.key,))
            yield Progress(artifact, state)

    def _extract(self, step):
        output = self._directory / "artifact"
        try:
            command = ["-nostdin", "-hide_banner", "-loglevel", "error", "-xerror",
                       "-max_alloc", "134217728", "-filter_threads", "1",
                       *_input_options(self.info.container), "-threads", "1", "-ss", _seconds(step.start_ms),
                       "-i", "source", "-map", f"0:{step.stream_index}", "-map_metadata", "-1",
                       "-map_chapters", "-1", "-threads", "1", "-y"]
            if step.kind == "audio":
                duration = step.end_ms - step.start_ms
                byte_limit = duration * PCM_RATE * 2 // 1000 + 4096
                command += ["-vn", "-sn", "-dn", "-t", _seconds(duration), "-ac", "1", "-ar", str(PCM_RATE),
                            "-c:a", "pcm_s16le", "-fflags", "+bitexact", "-f", "wav", output.name]
            else:
                edge = self._limits.frame_edge
                byte_limit = edge * edge * 4 + 65_536
                command += ["-an", "-sn", "-dn", "-frames:v", "1", "-vf",
                            f"scale={edge}:{edge}:force_original_aspect_ratio=decrease",
                            "-c:v", "png", "-pix_fmt", "rgb24", "-f", "image2", "-update", "1", output.name]
            _run(self._encoder, command, self._directory, self._limits, byte_limit)
            with output.open("rb") as result:
                data = result.read(byte_limit + 1)
            if not data or len(data) > byte_limit:
                raise MediaRejected("media_output_limit")
            if step.kind == "video":
                return RepresentativeFrame(self.info.source, step.stream_index,
                                           step.start_ms, _png_without_metadata(data))
            with wave.open(BytesIO(data)) as audio:
                samples = audio.getnframes()
                if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, PCM_RATE):
                    raise MediaRejected("invalid_audio_output")
                if not 1 <= samples <= duration * PCM_RATE // 1000:
                    raise MediaRejected("invalid_audio_output")
                pcm = audio.readframes(samples)
                if len(pcm) != samples * 2:
                    raise MediaRejected("invalid_audio_output")
            clean = BytesIO()
            with wave.open(clean, "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(PCM_RATE)
                audio.writeframes(pcm)
            return AudioChunk(self.info.source, step.stream_index,
                              TimeSpan(step.start_ms, step.end_ms), samples, clean.getvalue())
        except (EOFError, OSError, wave.Error):
            raise MediaRejected("invalid_media_output") from None
        finally:
            output.unlink(missing_ok=True)


def _tool(name):
    result = shutil.which(name, path=os.defpath)
    if result is None:
        raise MediaDependencyError("ffmpeg_and_ffprobe_required")
    return str(Path(result).resolve())


@contextmanager
def open_media(media: bytes, source: SourceRevision, *, scratch, limits=Limits()):
    """Open authorized bytes using an existing owner-only directory outside checkouts."""
    if not isinstance(media, bytes) or not 1 <= len(media) <= limits.input_bytes:
        raise MediaRejected("media_input_limit")
    if not isinstance(source, SourceRevision) or any(
        not isinstance(field, str) or not field.strip() for field in (source.source_id, source.revision)
    ):
        raise MediaRejected("invalid_source_revision")
    container = _container(media)
    encoder, probe = _tool("ffmpeg"), _tool("ffprobe")
    try:
        parent = Path(scratch).resolve(strict=True)
        mode = parent.stat()
    except OSError:
        raise MediaRejected("private_scratch_required") from None
    repo = Path(__file__).resolve().parents[2]
    if (not stat.S_ISDIR(mode.st_mode) or mode.st_uid != os.getuid() or mode.st_mode & 0o077
            or parent.is_relative_to(repo)
            or any((path / ".git").is_file() or (path / ".git" / "HEAD").is_file()
                   for path in (parent, *parent.parents))):
        raise MediaRejected("private_scratch_required")
    fingerprint = sha256(media).hexdigest()
    with TemporaryDirectory(prefix="media-", dir=parent) as tmp:
        directory = Path(tmp)
        fd = os.open(directory / "source", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as original:
            original.write(media)
        entries = ("format=duration,start_time:stream=index,codec_type,codec_name,width,height,"
                   "sample_rate,channels,start_time,duration:stream_disposition=attached_pic")
        output = _run(probe, ["-v", "error", "-max_alloc", "134217728", *_input_options(container),
                              "-threads", "1", "-show_entries", entries, "-of", "json", "source"],
                      directory, limits, MAX_PROBE_BYTES, capture=True)
        yield MediaSession(_parse_info(output, source, container, fingerprint, limits), directory, limits, encoder)


def transcribe_chunk(chunk: AudioChunk, *, provider: LocalTranscriber | None = None):
    """Validate an approved provider's output and retain provisional source-time evidence."""
    if provider is None:
        raise MediaDependencyError("verified_offline_transcriber_required")
    maximum = chunk.sample_count * 1000 // PCM_RATE
    segments = []
    previous = 0
    for utterance in _provider_utterances(provider, chunk.wav):
        if not isinstance(utterance, ProviderUtterance) or not isinstance(utterance.span, TimeSpan):
            raise MediaRejected("invalid_transcript_evidence")
        span, confidence = utterance.span, utterance.confidence
        if (len(segments) >= 1000 or type(span.start_ms) is not int or type(span.end_ms) is not int
                or not previous <= span.start_ms < span.end_ms <= maximum
                or not isinstance(utterance.text, str) or not 1 <= len(utterance.text.strip()) <= 4096
                or (confidence is not None and
                    (type(confidence) not in (float, int) or not math.isfinite(confidence) or not 0 <= confidence <= 1))):
            raise MediaRejected("invalid_transcript_evidence")
        start = chunk.seek_window.start_ms
        segments.append(TranscriptSegment(chunk.source, chunk.stream_index,
                                          TimeSpan(start + span.start_ms, start + span.end_ms),
                                          utterance.text, confidence))
        previous = span.end_ms
    return tuple(segments)



def _provider_utterances(provider, wav):
    try:
        yield from provider.transcribe(wav)
    except Exception:
        raise MediaRejected("offline_transcriber_failed") from None
