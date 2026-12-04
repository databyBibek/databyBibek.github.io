"""Evaluate the pinned offline decoder on fixed, locally synthesized English WAVs."""

import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
import wave

from media_intelligence.contracts import AudioChunk, SourceRevision, TimeSpan
from media_intelligence.ffmpeg_backend import MediaRejected, transcribe_chunk
from media_intelligence.pocketsphinx_adapter import LocalPocketSphinx


CASES = (
    ("baseline", "slt", "the quick brown fox jumps over the lazy dog", False),
    ("network", "slt", "check the routing table before restarting the switch", False),
    ("network", "rms", "check the routing table before restarting the switch", False),
    ("recovery", "kal16", "restore the database snapshot onto an isolated server", False),
    ("monitoring", "awb", "record the sensor alarm before changing the thresholds", False),
    ("network", "slt", "check the routing table before restarting the switch", True),
)


def word_edits(expected, actual):
    previous = list(range(len(actual) + 1))
    for row, word in enumerate(expected, start=1):
        current = [row]
        for column, observed in enumerate(actual, start=1):
            current.append(min(current[-1] + 1, previous[column] + 1,
                               previous[column - 1] + (word != observed)))
        previous = current
    return previous[-1]


def run_case(directory, provider, label, voice, text, noisy):
    path = directory / "speech.wav"
    args = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
            "-i", f"flite=text='{text}':voice={voice}"]
    if noisy:
        args.extend(["-f", "lavfi", "-i", "anoisesrc=amplitude=0.025:seed=9217",
                     "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first"])
    subprocess.run([*args, "-ar", "16000", "-ac", "1", str(path)], check=True, timeout=10)
    with wave.open(str(path), "rb") as audio:
        samples = audio.getnframes()
    offset = 2000
    end = offset + samples * 1000 // 16000
    source = SourceRevision("synthetic-benchmark", "1")
    chunk = AudioChunk(source, 1, TimeSpan(offset, end), samples, path.read_bytes())
    start = perf_counter()
    result = transcribe_chunk(chunk, provider=provider)
    elapsed = perf_counter() - start
    words = re.findall(r"[a-z0-9]+", " ".join(segment.text for segment in result).lower())
    timestamp_valid = all(
        segment.source == source and segment.requires_review
        and offset <= segment.span.start_ms < segment.span.end_ms <= end
        and (index == 0 or result[index - 1].span.end_ms <= segment.span.start_ms)
        for index, segment in enumerate(result)
    )
    if not timestamp_valid:
        raise MediaRejected("offline_speech_benchmark_timestamp_integrity")
    reference = text.split()
    return {"case": label, "voice": voice, "noisy": noisy, "reference_words": len(reference),
            "word_edits": word_edits(reference, words), "timed_segments": len(result),
            "seconds": round(elapsed, 3)}


def main():
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("approved_python")
    provider = LocalPocketSphinx(arguments.parse_args().approved_python)
    with TemporaryDirectory(prefix="dbb-asr-acceptance-") as directory:
        results = [run_case(Path(directory), provider, *row) for row in CASES]
    for result in results:
        print(json.dumps(result, sort_keys=True))
    print(json.dumps({key: sum(result[key] for result in results)
                      for key in ("reference_words", "word_edits", "timed_segments", "seconds")}))
    return int(not all(result["timed_segments"] for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
