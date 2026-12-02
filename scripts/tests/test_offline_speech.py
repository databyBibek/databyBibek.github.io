from pathlib import Path
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
import wave

from media_intelligence.contracts import AudioChunk, SourceRevision, TimeSpan
from media_intelligence.ffmpeg_backend import MediaRejected, open_media, transcribe_chunk
from media_intelligence.pocketsphinx_adapter import LocalPocketSphinx
from private_library.contracts import DiscoverySnapshot, Observation, Rights, SourceIdentity
from private_library.multimodal_bridge import project_transcript
from private_library.sqlite_registry import SQLiteRegistry


class OfflineSpeechTests(unittest.TestCase):
    def test_input_size_checked_before_worker(self):
        adapter = LocalPocketSphinx(Path(os.sys.executable).absolute())
        with self.assertRaisesRegex(MediaRejected, "offline_speech_chunk_limit"):
            adapter.transcribe(b"not wav")

    def test_native_speech_produces_reviewable_source_time(self):
        runtime = os.environ.get("DBB_POCKETSPHINX_PYTHON")
        ffmpeg = shutil.which("ffmpeg")
        if not runtime or not ffmpeg:
            self.skipTest("Explicit pinned speech runtime and FFmpeg are required")
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root / "fixture.wav"
        subprocess.run([
            ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
            "flite=text='the quick brown fox jumps over the lazy dog':voice=slt",
            "-ar", "16000", "-ac", "1", str(path),
        ], check=True, timeout=10)
        with wave.open(str(path), "rb") as audio:
            count = audio.getnframes()
        source = SourceRevision("synthetic-speech", "2")
        segments = transcribe_chunk(AudioChunk(source, 1, TimeSpan(2000, 2000 + count * 1000 // 16000),
                                               count, path.read_bytes()),
                                    provider=LocalPocketSphinx(runtime))
        self.assertEqual(" ".join(unit.text for unit in segments), "the quick brown fox jumps over the lazy dog")
        self.assertTrue(all(unit.source == source and unit.requires_review and unit.span.start_ms >= 2000
                            and unit.span.end_ms <= 2000 + count * 1000 // 16000 for unit in segments))


        with SQLiteRegistry(root / "registry.sqlite3", scope="fixture", supported_mime_types={"audio/wav"}) as registry:
            identity = SourceIdentity("synthetic", "speech")
            record, = registry.reconcile(DiscoverySnapshot("fixture", 1, True, (
                Observation(identity, "2", "audio/wav"),
            )))
            registry.set_rights(record.source_id, "2", Rights("owned", "internal", True, "denied"))
            lease = registry.claim(record.source_id)
            with open_media(path.read_bytes(), SourceRevision(record.source_id, "2"), scratch=root) as session:
                native = tuple(
                    segment for part in session.process() if isinstance(part.artifact, AudioChunk)
                    for segment in transcribe_chunk(part.artifact, provider=LocalPocketSphinx(runtime))
                )
                self.assertEqual(len(native), 9)
                registry.complete(lease, project_transcript(lease, session.info, native))
            stored = registry.read_units(record.source_id, "2")
            self.assertEqual(len(stored), 9)
            self.assertTrue(all(item.unit.quality == "uncertain" for item in stored))
