from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import wave

from media_intelligence.contracts import AudioChunk, ProviderUtterance, RepresentativeFrame, SourceRevision, TimeSpan
from media_intelligence.ffmpeg_backend import (
    Limits, MediaDependencyError, MediaRejected, _png_without_metadata, open_media, transcribe_chunk,
)


SOURCE = SourceRevision("synthetic-source", "r1")
TOOLS_PRESENT = shutil.which("ffmpeg", path=os.defpath) and shutil.which("ffprobe", path=os.defpath)


def make_wave(sample_rate=8_000, seconds=1):
    output = BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(b"\x01\x00" * sample_rate * seconds)
    return output.getvalue()


@unittest.skipUnless(TOOLS_PRESENT, "FFmpeg and FFprobe are optional local dependencies")
class MediaWorkerTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="c6-synthetic-")
        self.addCleanup(temporary.cleanup)
        self.scratch = Path(temporary.name)

    def test_audio_provenance_fingerprint_resume_and_cleanup(self):
        content = make_wave()
        caps = Limits(audio_chunk_ms=500, duration_ms=2_000)
        with open_media(content, SOURCE, scratch=self.scratch, limits=caps) as session:
            self.assertEqual("wav", session.info.container)
            self.assertEqual(sha256(content).hexdigest(), session.info.sha256)
            self.assertEqual(1_000, session.info.duration_ms)
            stream, = session.info.streams
            self.assertEqual((8_000, 1), (stream.sample_rate, stream.channels))
            first = next(session.process())
            self.assertEqual(TimeSpan(0, 500), first.artifact.seek_window)
            self.assertEqual(8_000, first.artifact.sample_count)
            self.assertIsInstance(first.artifact, AudioChunk)
            # Caller can persist this artifact/checkpoint before a worker is interrupted.
            checkpoint = first.checkpoint
        self.assertEqual([], list(self.scratch.iterdir()))

        with open_media(content, SOURCE, scratch=self.scratch, limits=caps) as session:
            second, = session.process(checkpoint)
            self.assertEqual(SOURCE, second.artifact.source)
            self.assertEqual(TimeSpan(500, 1_000), second.artifact.seek_window)
            self.assertEqual(8_000, second.artifact.sample_count)
            self.assertEqual([], list(session.process(second.checkpoint)))
            with self.assertRaisesRegex(MediaRejected, "^invalid_media_checkpoint$"):
                list(session.process(replace(checkpoint, completed=("unrecognized-step",))))
        with open_media(content, replace(SOURCE, revision="r2"), scratch=self.scratch, limits=caps) as session:
            with self.assertRaisesRegex(MediaRejected, "^media_checkpoint_mismatch$"):
                list(session.process(checkpoint))
        with open_media(content, SOURCE, scratch=self.scratch, limits=Limits(duration_ms=2_000)) as session:
            with self.assertRaisesRegex(MediaRejected, "^media_checkpoint_mismatch$"):
                list(session.process(checkpoint))

    def test_synthetic_mp4_metadata_frames_and_audio(self):
        fixture = self.scratch / "fixture.mp4"
        subprocess.run(
            [shutil.which("ffmpeg", path=os.defpath), "-v", "error", "-nostdin", "-f", "lavfi",
             "-i", "testsrc2=size=96x64:rate=12:duration=2", "-f", "lavfi", "-i",
             "sine=frequency=300:sample_rate=8000:duration=2", "-c:v", "mpeg4", "-c:a", "aac",
             "-metadata", "title=synthetic-private-sentinel", "-threads", "1", str(fixture)],
            check=True, capture_output=True, timeout=10,
        )
        with open_media(fixture.read_bytes(), SOURCE, scratch=self.scratch,
                        limits=Limits(frames=3, frame_edge=64)) as session:
            self.assertEqual("mov", session.info.container)
            self.assertNotIn("synthetic-private-sentinel", repr(session.info))
            self.assertEqual(("video", "audio"), tuple(item.kind for item in session.info.streams))
            self.assertEqual((96, 64), (session.info.streams[0].width, session.info.streams[0].height))
            artifacts = [result.artifact for result in session.process()]
            audio = artifacts[0]
            self.assertIsInstance(audio, AudioChunk)
            self.assertGreater(audio.sample_count, 0)
            self.assertEqual(44 + audio.sample_count * 2, len(audio.wav))
            frames = artifacts[1:]
            self.assertTrue(all(isinstance(item, RepresentativeFrame) for item in frames))
            self.assertEqual([333, 1000, 1666], [item.seek_anchor_ms for item in frames])
            for frame in frames:
                self.assertEqual(0, frame.stream_index)
                self.assertTrue(frame.png.startswith(b"\x89PNG"))
                self.assertEqual(64, int.from_bytes(frame.png[16:20], "big"))
                self.assertNotIn(b"synthetic-private-sentinel", frame.png)
                note = b"synthetic-private-sentinel"
                ancillary = len(note).to_bytes(4, "big") + b"tEXt" + note + b"\x00" * 4
                self.assertEqual(frame.png, _png_without_metadata(frame.png[:33] + ancillary + frame.png[33:]))

    def test_additional_audio_containers_and_webm(self):
        source = self.scratch / "fixture.wav"
        source.write_bytes(make_wave())
        fixtures = (
            ("flac", "flac", ["-i", str(source), "-c:a", "flac"]),
            ("mp3", "mp3", ["-i", str(source), "-c:a", "libmp3lame"]),
            ("ogg", "ogg", ["-i", str(source), "-c:a", "libvorbis"]),
            ("webm", "matroska", ["-f", "lavfi", "-i", "testsrc2=size=32x32:rate=12:duration=1",
                                 "-c:v", "libvpx"]),
        )
        for suffix, container, options in fixtures:
            with self.subTest(container=container):
                output = self.scratch / f"fixture.{suffix}"
                subprocess.run(
                    [shutil.which("ffmpeg", path=os.defpath), "-v", "error", "-nostdin", *options,
                     "-threads", "1", str(output)], check=True, capture_output=True, timeout=10,
                )
                with open_media(output.read_bytes(), SOURCE, scratch=self.scratch,
                                limits=Limits(frames=1, frame_edge=64)) as session:
                    self.assertEqual(container, session.info.container)
                    progress, = session.process()
                    self.assertIsInstance(progress.artifact, RepresentativeFrame if suffix == "webm" else AudioChunk)

    def test_input_limit_malformed_duration_and_channel_guard(self):
        for raw, caps, message in (
            (b"ffconcat version 1.0\nfile 'remote'\n", Limits(), "unsupported_container"),
            (b"\x00\x00\x00\x10ftypavif\x00\x00\x00\x00", Limits(), "unsupported_container"),
            (make_wave(), Limits(input_bytes=40), "media_input_limit"),
            (b"RIFF\x04\x00\x00\x00WAVE", Limits(), "media_decode_failed_or_limited"),
            (make_wave(seconds=2), Limits(duration_ms=1_000), "media_duration_limit"),
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(MediaRejected, f"^{message}$"):
                    with open_media(raw, SOURCE, scratch=self.scratch, limits=caps):
                        self.fail("invalid input opened")
                self.assertEqual([], list(self.scratch.iterdir()))

    def test_time_limit_suppresses_native_error_details_and_cleans_scratch(self):
        failure = subprocess.TimeoutExpired(["synthetic-private-argument"], 1)
        with patch("media_intelligence.ffmpeg_backend.subprocess.run", side_effect=failure):
            with self.assertRaisesRegex(MediaRejected, "^media_wall_time_limit$"):
                with open_media(make_wave(), SOURCE, scratch=self.scratch):
                    self.fail("timed out probe unexpectedly returned")
        self.assertEqual([], list(self.scratch.iterdir()))

    def test_private_scratch_required(self):
        self.scratch.chmod(0o755)
        with self.assertRaisesRegex(MediaRejected, "^private_scratch_required$"):
            with open_media(make_wave(), SOURCE, scratch=self.scratch):
                self.fail("shared scratch accepted")


class TranscriptContractTests(unittest.TestCase):
    def test_explicit_provider_preserves_source_times_and_review_status(self):
        chunk = AudioChunk(SOURCE, 2, TimeSpan(1_000, 1_500), 8_000, b"synthetic PCM")
        with self.assertRaisesRegex(MediaDependencyError, "^verified_offline_transcriber_required$"):
            transcribe_chunk(chunk)
        provider = Mock()
        provider.transcribe.return_value = (ProviderUtterance(TimeSpan(25, 425), "Synthetic fixture", None),)
        segment, = transcribe_chunk(chunk, provider=provider)
        provider.transcribe.assert_called_once_with(chunk.wav)
        self.assertEqual((SOURCE, 2, TimeSpan(1_025, 1_425), None, True),
                         (segment.source, segment.stream_index, segment.span, segment.confidence,
                          segment.requires_review))
        provider.transcribe.return_value = (ProviderUtterance(TimeSpan(25, 600), "Out of range", 0.2),)
        with self.assertRaisesRegex(MediaRejected, "^invalid_transcript_evidence$"):
            transcribe_chunk(chunk, provider=provider)

        provider.transcribe.side_effect = ValueError("synthetic-private-upstream-details")
        with self.assertRaisesRegex(MediaRejected, "^offline_transcriber_failed$"):
            transcribe_chunk(chunk, provider=provider)
