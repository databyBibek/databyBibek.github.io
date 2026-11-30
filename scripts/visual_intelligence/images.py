"""Bounded local image validation, measurement and private evidence extraction."""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import math
import struct

from PIL import Image, ImageStat, UnidentifiedImageError

from visual_intelligence.contracts import (
    ConceptDraft, ImageMetadata, OCRResult, VisualAnalysis, VisualKind,
)
from visual_intelligence.sensitivity import detect_sensitive


VERSION = "c5-raster-v1"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
FORMATS = ("PNG", "JPEG", "WEBP")
MAX_OCR_WORDS = 2_000


class ImageRejected(ValueError):
    """Bad or unsupported input. Messages include no source data."""


@dataclass(frozen=True)
class ImageLimits:
    max_bytes: int = 12 * 1024 * 1024
    max_pixels: int = 8_000_000
    max_side: int = 8_192
    max_metadata_bytes: int = 256 * 1024
    max_ocr_side: int = 2_048

    def __post_init__(self):
        ceilings = (16 * 1024 * 1024, 12_000_000, 8_192, 512 * 1024, 2_048)
        values = (self.max_bytes, self.max_pixels, self.max_side, self.max_metadata_bytes, self.max_ocr_side)
        if any(type(value) is not int or not 1 <= value <= cap for value, cap in zip(values, ceilings, strict=True)):
            raise ValueError("Invalid image resource limits.")


def _inspect_png(data, metadata_limit):
    # Pillow verifies CRCs. Inspect headers first to keep compressed metadata away
    # from parsers even when it appears after the image data.
    offset = len(PNG_MAGIC)
    metadata_bytes = 0
    for _ in range(4_096):
        if offset + 12 > len(data):
            break
        length = int.from_bytes(data[offset:offset + 4], "big")
        tag = data[offset + 4:offset + 8]
        end = offset + length + 12
        if end > len(data):
            break
        if tag in (b"acTL", b"fcTL", b"fdAT"):
            raise ImageRejected("Animated images are unsupported.")
        if tag in (b"zTXt", b"iCCP"):
            raise ImageRejected("Compressed PNG metadata is unsupported.")
        if tag == b"iTXt":
            start = offset + 8
            keyword_end = data.find(b"\0", start, min(start + length, start + 80))
            if keyword_end < 0 or keyword_end + 2 >= start + length or data[keyword_end + 1] != 0:
                raise ImageRejected("Compressed or malformed PNG metadata is unsupported.")
        if tag in (b"tEXt", b"iTXt", b"eXIf"):
            metadata_bytes += length
            if metadata_bytes > metadata_limit:
                raise ImageRejected("PNG metadata exceeds limits.")
        if tag == b"IEND" and length == 0 and end == len(data):
            return
        offset = end
    raise ImageRejected("Invalid PNG container.")


def _inspect_jpeg_metadata(data, limit):
    if not data.endswith(b"\xff\xd9"):
        raise ImageRejected("Invalid JPEG container.")
    offset = 2
    metadata = 0
    # APPn, comments and the first scan header are bounded before the codec.
    for _ in range(4_096):
        if offset >= len(data) or data[offset] != 255:
            break
        while offset < len(data) and data[offset] == 255:
            offset += 1
        if offset >= len(data):
            break
        tag = data[offset]
        offset += 1
        if tag == 0xD9:
            break
        if offset + 2 > len(data):
            break
        size = int.from_bytes(data[offset:offset + 2], "big")
        if size < 2 or offset + size > len(data):
            break
        if 0xE0 <= tag <= 0xEF or tag == 0xFE:
            metadata += size - 2
            if metadata > limit:
                raise ImageRejected("JPEG metadata exceeds limits.")
        if tag == 0xDA:
            return
        offset += size
    raise ImageRejected("Invalid JPEG container.")


def _inspect_webp(data, limit):
    if int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise ImageRejected("Invalid WebP container.")
    offset = 12
    metadata = 0
    for _ in range(4_096):
        if offset == len(data):
            return
        if offset + 8 > len(data):
            break
        tag = data[offset:offset + 4]
        size = int.from_bytes(data[offset + 4:offset + 8], "little")
        if tag in (b"EXIF", b"XMP ", b"ICCP"):
            metadata += size
            if metadata > limit:
                raise ImageRejected("WebP metadata exceeds limits.")
        if tag in (b"ANIM", b"ANMF"):
            raise ImageRejected("Animated images are unsupported.")
        offset += size + (size & 1) + 8
    raise ImageRejected("Invalid WebP container.")


def _dpi(info):
    value = info.get("dpi")
    if isinstance(value, tuple) and len(value) == 2 and all(
        type(number) in (int, float) and math.isfinite(number) and 0 < number <= 12_000
        for number in value
    ):
        return tuple(float(number) for number in value)
    return None


def _check_geometry(image, limits):
    width, height = image.size
    if min(width, height) < 1 or max(width, height) > limits.max_side or width * height > limits.max_pixels:
        raise ImageRejected("Image dimensions exceed limits.")
    if getattr(image, "n_frames", 1) != 1:
        raise ImageRejected("Animated or multiframe images are unsupported.")


def _metadata(image, encoded_bytes):
    private_keys = {"icc_profile", "xmp", "exif", "comment"}
    ordinary = {"dpi", "gamma", "transparency", "jfif", "jfif_version", "jfif_unit",
                "jfif_density", "srgb", "aspect", "loop", "background"}
    has_metadata = bool(private_keys.intersection(image.info) or set(image.info) - ordinary)
    return ImageMetadata(image.format, image.width, image.height, image.mode,
                         encoded_bytes, has_metadata, _dpi(image.info))


def _grayscale(image):
    if image.has_transparency_data:
        with image.convert("RGBA") as foreground, Image.new("RGBA", image.size, "white") as background:
            background.alpha_composite(foreground)
            return background.convert("L")
    return image.convert("L")


def _open_and_measure(data, limits):
    if not isinstance(data, bytes) or not 1 <= len(data) <= limits.max_bytes:
        raise ImageRejected("Image bytes exceed limits or are empty.")
    if data.startswith(PNG_MAGIC):
        _inspect_png(data, limits.max_metadata_bytes)
    elif data.startswith(b"\xff\xd8"):
        _inspect_jpeg_metadata(data, limits.max_metadata_bytes)
    elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        _inspect_webp(data, limits.max_metadata_bytes)
    else:
        raise ImageRejected("Unsupported image signature.")

    try:
        with Image.open(BytesIO(data), formats=FORMATS) as header:
            _check_geometry(header, limits)
            metadata = _metadata(header, len(data))
            header.verify()
        with Image.open(BytesIO(data), formats=FORMATS) as image:
            _check_geometry(image, limits)
            image.load()
            return metadata, _grayscale(image)
    except ImageRejected:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError,
            struct.error, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageRejected("Malformed or unsafe raster image.") from None


def _quality(gray):
    flags = []
    if min(gray.size) < 256:
        flags.append("low_resolution")
    with gray.copy() as sample:
        sample.thumbnail((128, 128))
        stat = ImageStat.Stat(sample)
        if stat.stddev[0] < 12:
            flags.append("low_contrast")
        if stat.mean[0] < 25:
            flags.append("dark")
        elif stat.mean[0] > 245:
            flags.append("bright")
    return tuple(flags)


def _dhash(gray):
    value = 0
    with gray.resize((9, 8), Image.Resampling.LANCZOS) as icon:
        values = tuple(icon.get_flattened_data())
    for y in range(8):
        for x in range(8):
            value = (value << 1) | (values[y * 9 + x] > values[y * 9 + x + 1])
    return value


def perceptual_distance(left, right):
    if any(type(value) is not int or not 0 <= value < 2**64 for value in (left, right)):
        raise ValueError("Invalid image fingerprint.")
    return (left ^ right).bit_count()


def _ocr(gray, provider, max_side):
    if provider is None:
        return OCRResult("not_run")
    # A clean pixel copy strips retained EXIF, profiles, names and textual chunks.
    # Coordinates stay in the original raster space when feasible.
    if max(gray.size) > max_side:
        return OCRResult("limit")
    with Image.new("L", gray.size) as clean:
        clean.paste(gray)
        destination = BytesIO()
        clean.save(destination, format="PNG")
    result = provider.recognize(destination.getvalue(), width=gray.width, height=gray.height)
    if (not isinstance(result, OCRResult)
            or result.status not in ("detected", "no_text_detected", "timeout", "limit", "failed", "unavailable")
            or (result.status == "detected") != bool(result.words)):
        return OCRResult("failed")
    if len(result.words) > MAX_OCR_WORDS:
        return OCRResult("limit")
    if any(
        not word.text.strip() or len(word.text) > 512
        or len(word.line) != 3 or any(type(index) is not int or index < 0 for index in word.line)
        or not math.isfinite(word.confidence) or not 0 <= word.confidence <= 100
        or not 0 <= word.region.x < gray.width or not 0 <= word.region.y < gray.height
        or min(word.region.width, word.region.height) < 1
        or word.region.x + word.region.width > gray.width or word.region.y + word.region.height > gray.height
        for word in result.words
    ):
        return OCRResult("failed")
    return result


def analyze_image(data, *, source, rights, kind=VisualKind.UNKNOWN, limits=ImageLimits(), ocr=None):
    """Return private evidence from authorized raster bytes."""
    if rights.retain_original is not True or rights.process_original is not True:
        raise PermissionError("Visual source is not authorized for processing.")
    if any(not isinstance(value, str) or not value.strip() or len(value) > 512
           for value in (source.provider, source.source_id, source.revision)):
        raise ValueError("A bounded source identity and revision are required.")
    if not isinstance(kind, VisualKind):
        raise ValueError("Use a controlled visual kind.")
    metadata, gray = _open_and_measure(data, limits)
    with gray:
        digest = _dhash(gray)
        flags = _quality(gray)
        recognized = _ocr(gray, ocr, limits.max_ocr_side)
    advanced = (
        kind not in (VisualKind.SCREENSHOT, VisualKind.SCAN)
        or len(recognized.words) < 4
        or any(word.confidence < 60 for word in recognized.words)
    )
    return VisualAnalysis(source, kind, metadata, sha256(data).hexdigest(), digest, flags,
                          recognized, detect_sensitive(recognized.words), advanced, VERSION)


CONCEPTS = {
    VisualKind.PHOTOGRAPH: "Illustrate a fictional workspace with neutral surfaces and anonymous objects.",
    VisualKind.SCREENSHOT: "Draw a fictional technical interface with generic controls and placeholder labels.",
    VisualKind.SCAN: "Draw a fictional document with generic sections and placeholder lines.",
    VisualKind.NETWORK_DIAGRAM: "Draw an abstract client, switch and service diagram with fictional labels.",
    VisualKind.INFRASTRUCTURE: "Draw a conceptual equipment room with a fictional layout and generic hardware.",
    VisualKind.EQUIPMENT: "Draw generic equipment with a fictional exterior and anonymous controls.",
    VisualKind.TECHNICAL_DRAWING: "Draw a conceptual component using fictional geometry and placeholder labels.",
    VisualKind.HANDWRITING: "Illustrate a fictional notebook with generic marks and placeholder lines.",
}


def prepare_concept(analysis, *, rights):
    """Produce a curated prompt without copying OCR, geometry, or metadata."""
    if any(value is not True for value in (
        rights.retain_original, rights.process_original, rights.prepare_concept,
    )):
        raise PermissionError("Concept preparation is not authorized.")
    if analysis.kind not in CONCEPTS:
        raise ValueError("Specify a reviewed educational visual kind.")
    return ConceptDraft(CONCEPTS[analysis.kind])
