"""Optional bounded offline speech recognition for approved local evaluation."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json

from .contracts import ProviderUtterance, TimeSpan
from .ffmpeg_backend import Limits, MediaDependencyError, MediaRejected, _run


class LocalPocketSphinx:
    def __init__(self, approved_python):
        self.python = Path(approved_python)
        if not self.python.is_absolute() or not self.python.is_file():
            raise MediaDependencyError("verified_pocketsphinx_python_required")

    def transcribe(self, wav):
        if type(wav) is not bytes or not 44 <= len(wav) <= 16_000 * 20 * 2 + 4096:
            raise MediaRejected("offline_speech_chunk_limit")
        with TemporaryDirectory(prefix="dbb-offline-speech-") as workspace:
            directory = Path(workspace)
            (directory / "speech.wav").write_bytes(wav)
            payload = _run(
                str(self.python), ["-I", str(Path(__file__).with_name("_pocketsphinx_worker.py").resolve())],
                directory, Limits(wall_seconds=12, cpu_seconds=8), 64 * 1024, capture=True,
            )
        try:
            rows = json.loads(payload)
            if type(rows) is not list or len(rows) > 1000:
                raise ValueError
            return tuple(ProviderUtterance(TimeSpan(start, end), word) for start, end, word in rows)
        except (TypeError, ValueError):
            raise MediaRejected("invalid_offline_speech_result") from None
