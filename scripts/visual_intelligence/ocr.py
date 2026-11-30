"""Optional offline OCR via a trusted local Tesseract executable."""

from dataclasses import dataclass
import math
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
from time import monotonic

from visual_intelligence.contracts import OCRResult, OCRWord, Region


TSV_HEADER = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"


class _OutputLimit(RuntimeError):
    pass


def _run_bounded(command, data, *, seconds, output_limit):
    deadline = monotonic() + seconds
    # The child receives only clean pixels, a small environment, and local args.
    environment = {"PATH": os.defpath, "LC_ALL": "C", "OMP_THREAD_LIMIT": "1"}
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=environment, bufsize=0) as process:
        result = bytearray()
        pending = memoryview(data)
        try:
            with selectors.DefaultSelector() as selector:
                for stream, event in ((process.stdin, selectors.EVENT_WRITE),
                                      (process.stdout, selectors.EVENT_READ)):
                    os.set_blocking(stream.fileno(), False)
                    selector.register(stream, event)
                while selector.get_map():
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    for key, event in selector.select(remaining):
                        stream = key.fileobj
                        try:
                            if event == selectors.EVENT_WRITE:
                                pending = pending[os.write(stream.fileno(), pending[:65_536]):]
                                finished = not pending
                            else:
                                chunk = os.read(stream.fileno(), min(65_536, output_limit - len(result) + 1))
                                result.extend(chunk)
                                if len(result) > output_limit:
                                    raise _OutputLimit
                                finished = not chunk
                        except BrokenPipeError:
                            finished = True
                        except BlockingIOError:
                            continue
                        if finished:
                            selector.unregister(stream)
                            stream.close()
            if process.wait(timeout=max(0, deadline - monotonic())) != 0:
                raise OSError("Local OCR exited unsuccessfully.")
            return bytes(result)
        finally:
            if process.poll() is None:
                process.kill()


def _parse_tsv(data, *, width, height, max_words, version):
    lines = data.decode("utf-8").splitlines()
    if not lines or lines[0] != TSV_HEADER:
        raise ValueError("Unrecognized OCR output.")
    words = []
    for line in lines[1:]:
        fields = line.split("\t", 11)
        if len(fields) != 12:
            raise ValueError("Malformed OCR row.")
        if fields[0] != "5" or not fields[11].strip():
            continue
        x, y, w, h = map(int, fields[6:10])
        confidence = float(fields[10])
        if (min(x, y) < 0 or min(w, h) < 1 or x + w > width or y + h > height
                or not math.isfinite(confidence) or not 0 <= confidence <= 100):
            raise ValueError("Invalid OCR coordinates or confidence.")
        line_id = tuple(map(int, fields[2:5]))
        words.append(OCRWord(fields[11].strip(), Region(x, y, w, h), confidence, line_id))
        if len(words) > max_words:
            raise _OutputLimit
    return OCRResult("detected" if words else "no_text_detected", tuple(words), version)


@dataclass(frozen=True)
class TesseractOCR:
    executable: str = "tesseract"
    language: str = "eng"
    engine_version: str = "tesseract-cli"
    timeout_seconds: float = 10
    max_output_bytes: int = 256 * 1024
    max_words: int = 2_000

    def __post_init__(self):
        if (not re.fullmatch(r"[a-z0-9_]{1,16}", self.language)
                or not re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", self.engine_version)
                or not 0.01 <= self.timeout_seconds <= 30
                or type(self.max_output_bytes) is not int or not 1 <= self.max_output_bytes <= 512 * 1024
                or type(self.max_words) is not int or not 1 <= self.max_words <= 2_000):
            raise ValueError("Invalid OCR configuration.")

    def recognize(self, png: bytes, *, width: int, height: int):
        binary = shutil.which(self.executable)
        if binary is None:
            return OCRResult("unavailable", provider_version=self.engine_version)
        if not png or not 1 <= len(png) <= 8 * 1024 * 1024 or not (1 <= width <= 2_048 and 1 <= height <= 2_048):
            return OCRResult("limit", provider_version=self.engine_version)
        command = [str(Path(binary).resolve()), "stdin", "stdout", "-l", self.language, "--psm", "6", "tsv"]
        try:
            result = _run_bounded(command, png, seconds=self.timeout_seconds, output_limit=self.max_output_bytes)
            return _parse_tsv(result, width=width, height=height, max_words=self.max_words,
                              version=self.engine_version)
        except (TimeoutError, subprocess.TimeoutExpired):
            status = "timeout"
        except _OutputLimit:
            status = "limit"
        except (OSError, ValueError):
            status = "failed"
        return OCRResult(status, provider_version=self.engine_version)
