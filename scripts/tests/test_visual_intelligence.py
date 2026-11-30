"""Synthetic raster fixtures only. Pillow and Tesseract are optional in main CI."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import shutil
import tempfile
import unittest

try:
    from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
except ImportError:
    Image = None

from visual_intelligence.contracts import OCRResult, OCRWord, Region, Representation, VisualKind, VisualRights, VisualSource
from visual_intelligence.ocr import TesseractOCR
from visual_intelligence.sensitivity import detect_sensitive

if Image is not None:
    from visual_intelligence.images import ImageLimits, ImageRejected, analyze_image, perceptual_distance, prepare_concept

SOURCE = VisualSource("synthetic-provider", "private-synthetic-id", "synthetic-revision")
RIGHTS = VisualRights(True, True, True)
MARKER = "synthetic-private-metadata-marker"


def _encode(image, format="PNG", **kwargs):
    output = BytesIO()
    image.save(output, format=format, **kwargs)
    return output.getvalue()


@unittest.skipIf(Image is None, "Optional pinned Pillow wheel is unavailable")
class VisualTests(unittest.TestCase):
    def analyze(self, data, **kwargs):
        return analyze_image(data, source=SOURCE, rights=RIGHTS, **kwargs)

    def test_formats_signature_and_technical_metadata(self):
        with Image.new("RGB", (320, 180), "white") as image:
            for format in ("JPEG", "PNG", "WEBP"):
                with self.subTest(format=format):
                    data = _encode(image, format)
                    result = self.analyze(data, kind=VisualKind.PHOTOGRAPH)
                    self.assertEqual((result.metadata.format, result.metadata.width, result.metadata.height),
                                     (format, 320, 180))
                    self.assertEqual(result.exact_sha256, sha256(data).hexdigest())
                    self.assertEqual(result.source.revision, SOURCE.revision)
                    self.assertEqual(result.representation, Representation.ORIGINAL)
                    self.assertTrue(result.advanced_visual_review_required)
                    self.assertIn("low_contrast", result.quality_flags)
            with self.assertRaisesRegex(ImageRejected, "Unsupported image signature"):
                self.analyze(_encode(image, "GIF"))

    def test_fingerprint_advisory_survives_simple_rescale(self):
        with Image.linear_gradient("L").rotate(90) as image, image.resize((128, 128)) as smaller:
            first, second = self.analyze(_encode(image)), self.analyze(_encode(smaller))
        self.assertNotEqual(first.exact_sha256, second.exact_sha256)
        self.assertLessEqual(perceptual_distance(first.dhash64, second.dhash64), 4)

    def test_malformed_large_compressed_metadata_and_animation_are_held(self):
        with Image.new("L", (256, 256), "white") as image:
            data = _encode(image)
            with self.assertRaisesRegex(ImageRejected, "dimensions"):
                self.analyze(data, limits=ImageLimits(max_pixels=1_000))
            with self.assertRaisesRegex(ImageRejected, "bytes"):
                self.analyze(data, limits=ImageLimits(max_bytes=20))
            with self.assertRaisesRegex(ImageRejected, "Invalid PNG"):
                self.analyze(data[:-2])
            malformed = bytearray(data)
            malformed[29] ^= 0x01  # IHDR CRC, geometry unchanged
            with self.assertRaisesRegex(ImageRejected, "Malformed"):
                self.analyze(bytes(malformed))
            with self.assertRaisesRegex(ImageRejected, "Invalid JPEG"):
                self.analyze(_encode(image, "JPEG")[:-2])
            with self.assertRaisesRegex(ImageRejected, "Invalid WebP"):
                self.analyze(_encode(image, "WEBP")[:-2])
            private = PngImagePlugin.PngInfo()
            private.add_text("Comment", MARKER, zip=True)
            with self.assertRaisesRegex(ImageRejected, "Compressed PNG"):
                self.analyze(_encode(image, pnginfo=private))
            private = PngImagePlugin.PngInfo()
            private.add_text("Comment", MARKER)
            with self.assertRaisesRegex(ImageRejected, "metadata exceeds"):
                self.analyze(_encode(image, pnginfo=private), limits=ImageLimits(max_metadata_bytes=20))
            with Image.new("L", image.size, "black") as frame:
                with self.assertRaisesRegex(ImageRejected, "Animated"):
                    self.analyze(_encode(image, save_all=True, append_images=[frame], duration=10))

    def test_ocr_gets_clean_raster_result_keeps_private_regions(self):
        class StubOCR:
            def recognize(self, png, *, width, height):
                assert MARKER.encode() not in png
                with Image.open(BytesIO(png)) as raster:
                    assert not raster.info
                return OCRResult("detected", (
                    OCRWord("Password:", Region(1, 2, 10, 12), 98, (1, 1, 1)),
                    OCRWord("private-synthetic-value", Region(12, 2, 50, 10), 98, (1, 1, 1)),
                    OCRWord("10.20.30.40", Region(1, 20, 50, 10), 96, (1, 1, 2)),
                ), "stub-v1")

        with Image.new("RGBA", (120, 48), (0, 0, 0, 0)) as image:
            private = PngImagePlugin.PngInfo()
            private.add_text("Comment", MARKER)
            result = self.analyze(_encode(image, pnginfo=private), kind=VisualKind.SCREENSHOT, ocr=StubOCR())
        self.assertTrue(result.metadata.embedded_metadata_present)
        self.assertTrue("bright" in result.quality_flags)  # Transparent pixels stay invisible.
        self.assertEqual({finding.kind for finding in result.sensitive_findings},
                         {"credential_label", "internal_address"})
        first = next(f for f in result.sensitive_findings if f.kind == "credential_label")
        self.assertEqual(first.region, Region(1, 2, 61, 12))
        self.assertNotIn("private-synthetic-value", repr(result))
        self.assertNotIn(MARKER, repr(result))
        draft = prepare_concept(result, rights=RIGHTS)
        self.assertEqual(draft.representation, Representation.CONCEPTUAL)
        self.assertTrue(draft.independent_review_required)
        for value in (MARKER, "private-synthetic-value", "10.20.30.40", SOURCE.source_id, SOURCE.revision):
            self.assertNotIn(value, draft.description)

    def test_authorization_advanced_review_and_coordinate_bounds(self):
        class InvalidCoordinates:
            def recognize(self, png, *, width, height):
                return OCRResult("detected", (OCRWord("text", Region(width, 0, 5, 5), 91, (1, 1, 1)),))

        with Image.new("RGB", (300, 300), "white") as image:
            data = _encode(image)
            with self.assertRaises(PermissionError):
                analyze_image(data, source=SOURCE, rights=VisualRights(True, False, True))
            result = self.analyze(data, kind=VisualKind.HANDWRITING, ocr=InvalidCoordinates())
            self.assertTrue(result.advanced_visual_review_required)
            self.assertEqual(result.ocr.status, "failed")
            with self.assertRaises(PermissionError):
                prepare_concept(result, rights=VisualRights(True, True, False))
            with self.assertRaisesRegex(ValueError, "reviewed educational"):
                prepare_concept(self.analyze(data), rights=RIGHTS)
            limited = self.analyze(data, kind=VisualKind.SCAN, limits=ImageLimits(max_ocr_side=200),
                                   ocr=InvalidCoordinates())
            self.assertEqual(limited.ocr.status, "limit")

    @unittest.skipUnless(shutil.which("tesseract"), "Local Tesseract is unavailable")
    def test_real_offline_ocr_with_english_synthetic_screenshot(self):
        font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        if not font_path.is_file():
            self.skipTest("Known local fixture font unavailable")
        with Image.new("RGB", (860, 180), "white") as image:
            draw = ImageDraw.Draw(image)
            draw.text((25, 22), "Synthetic device status", fill="black",
                      font=ImageFont.truetype(str(font_path), 42))
            draw.text((25, 92), "IP address 192.168.25.10", fill="black",
                      font=ImageFont.truetype(str(font_path), 40))
            result = self.analyze(_encode(image), kind=VisualKind.SCREENSHOT, ocr=TesseractOCR())
        if result.ocr.status == "failed":
            # Hosts with the executable but without the English vocabulary can
            # run the dependency-free parser and resource tests below.
            import subprocess
            languages = subprocess.check_output(["tesseract", "--list-langs"], text=True, timeout=4)
            if "eng" not in languages.splitlines():
                self.skipTest("Local English OCR vocabulary is unavailable")
        self.assertEqual(result.ocr.status, "detected")
        text = " ".join(word.text for word in result.ocr.words)
        self.assertIn("Synthetic device status", text)
        self.assertIn("192.168.25.10", text)
        self.assertIn("internal_address", {finding.kind for finding in result.sensitive_findings})
        self.assertTrue(all(0 <= word.region.x < 860 and 0 <= word.region.y < 180 for word in result.ocr.words))


class OCRSafetyTests(unittest.TestCase):
    def _executable(self, path, body):
        path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        path.chmod(0o700)
        return str(path)

    def test_missing_timeout_and_unbounded_output_are_safe_statuses(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            missing = TesseractOCR(executable=str(root / "absent"))
            self.assertEqual(missing.recognize(b"fake", width=3, height=3).status, "unavailable")
            slow = self._executable(root / "slow", "exec sleep 5")
            provider = TesseractOCR(executable=slow, timeout_seconds=0.05)
            self.assertEqual(provider.recognize(b"fake", width=3, height=3).status, "timeout")
            noisy = self._executable(root / "noisy", "while :; do printf 'synthetic repeat line\\n'; done")
            provider = TesseractOCR(executable=noisy, max_output_bytes=64)
            self.assertEqual(provider.recognize(b"fake", width=3, height=3).status, "limit")

    def test_sensitive_regions_hold_internal_addresses_and_label_types(self):
        lines = ("Student name: Example", "MAC address 00:11:22:33:44:55", "fe80::1",
                 "test@example.invalid", "Badge reader status", "203.0.113.10")
        words = tuple(OCRWord(text, Region(1, index * 10, 9, 9), 98, (1, 1, index))
                      for index, text in enumerate(lines))
        results = detect_sensitive(words)
        kinds = {finding.kind for finding in results}
        self.assertTrue({"personal_or_organization_label", "equipment_identifier_label", "mac_address",
                         "internal_address", "email_address", "physical_security_label"} <= kinds)
        self.assertFalse(any(finding.region.y == 50 for finding in results))
