# Phase C.5 — Private visual evidence foundation

## Architecture and scope

`visual_intelligence.images.analyze_image` accepts bounded raster bytes, revision-pinned source identity, explicit retention and processing permissions, and an optional caller-supplied visual kind. Detection and decode use the input bytes. Supported single-frame formats are PNG, JPEG, and WebP. The same raster path handles synthetic photographs, screenshots, rasterized scans, equipment and infrastructure imagery, diagrams, technical drawings, and handwriting samples. File type detection does not infer subject or origin.

The private analysis stores technical metadata, original-raster dimensions, byte size, an optional validated DPI pair, metadata presence, basic quality flags, and source revision. It computes SHA-256 of original bytes and a 64-bit grayscale dHash. SHA-256 identifies exact byte matches. Hamming distance on dHash can nominate similar imagery after simple resizing. Crops, rotations, contrast, and common layouts can undermine similarity accuracy. Neither fingerprint establishes shared rights, remediation status, or exact visual equivalence.

`OCRProvider` takes a metadata-free grayscale PNG and returns private words, confidence, and original stored-raster coordinates. The optional `TesseractOCR` adapter runs local Tesseract using pipes. OCR is skipped if a raster exceeds the OCR size limit. Preserve orientation separately where needed. Coordinates refer to the stored pixel grid and require a reviewed mapping before an EXIF-oriented display overlay. Sensitivity output contains indicator types and boxes with drawn text omitted. It can flag credentials and labels, local IPv4 and IPv6 addresses, email and MAC addresses, personal or organization labels, equipment identifiers, and physical-security labels. These are conservative OCR indicators and cannot establish clearance. Logos, faces, handwriting, non-English text, and unlabeled physical or logical layouts can escape detection.

A caller-provided diagram, infrastructure, equipment, drawing, handwriting, photograph, or unknown label asks for further visual review. Raster scans or screenshots with insufficient or low-confidence OCR also request review. The flag does not certify any image or determine whether text is absent. `VisionProvider` is a replaceable private interface for reviewed local models with region-based and uncertain observations. C.5 invokes no implementation of that interface and downloads no weights.

## Confidentiality-aware transformation

`prepare_concept` independently requires retention, processing, and transformation permission. It selects a fixed fictional prompt scaffold from a reviewed visual kind. It copies no source IDs, OCR words, topology, coordinates, metadata, or images. This is a constrained starting point for a later editorial workflow. It does not generate an illustration. Review the draft for indirect identification, reconstruction risk, rights, relevance, and technical accuracy before sharing even a description.

Analysis explicitly labels the source as original evidence. The cross-stage representation contract distinguishes conceptual, reconstructed, and AI-generated illustrations. The only produced draft is labeled conceptual and requires independent review. The later editorial and publication boundaries must track authorization independently and prevent a derivative from being presented as authentic professional evidence.

## Security and resource limits

- Default input is 12 MiB, 8 million pixels, and an 8,192-pixel side limit, with hard configuration ceilings. Signature preflights bound recognized metadata and reject compressed PNG metadata, animated containers, and malformed lengths. Header geometry is checked before pixel loading. Pillow verifies and decodes allowed raster formats. Raw EXIF, GPS, XMP text, comments, and profiles are never returned or forwarded to OCR. Alpha is composited onto white so invisible source pixels do not become OCR content.
- OCR receives an in-memory metadata-free raster at most 2,048 pixels per side. The local POSIX process uses one OpenMP thread, bounded pipe I/O, a default ten-second wall timeout, a 256 KiB output limit, and a 2,000-word bound. It receives a small fixed environment and emits structured failure statuses. Raw engine errors are discarded. The adapter neither contacts an external service nor writes an input or output file.
- Only a trusted private caller can resolve source rights and choose the binary or provider. Live processing needs a credential-free, egress-denied worker, CPU and memory limits around native codecs, updated verified dependencies, and reviewed language packs. Keep source bytes, OCR, fingerprints, indicators, and logs inside the private boundary. Decoder input limits do not replace OS sandboxing. PDFs and office containers enter through C.4, with authorized raster handoff after the relevant adapter and scan review.

## Tool and model review

| Tool or approach | Role and evaluation | License and readiness |
|---|---|---|
| Pillow 13.0.0 | Installed and tested for bounded PNG, JPEG and WebP inspection and transforms. | Wheel pinned by SHA-256 for CPython 3.12. PyPI identifies MIT-CMU. Review bundled codec notices for distribution. |
| Tesseract 5.5.0 and installed English pack | Real local OCR, with observed region and word accuracy on one clean synthetic image. | Tesseract and the installed `tessdata_fast` English pack are Apache-2.0. Pack uses about 4 MiB locally. No additional files downloaded. |
| OCRmyPDF and deterministic geometry tools | Candidate offline rasterization and evidence-region support for future scanned-document or technical-layout evaluation. | Evaluate the chosen Python package, renderers, and codec licenses separately. No integration or live-document evaluation here. |
| Local OCR/layout models and CLIP-style encoders | Potential handwriting, layout, and image-similarity research. Embeddings alone cannot establish diagram semantics, textual accuracy, or project membership. | Pin and verify exact code and weight licenses, hashes, operating limits, and offline runtime before testing. No unapproved artifact fetched. |

## Verification and integration

All 54 Python tests passed, including eight C.5 tests using synthetic images. Real local Tesseract read 6/6 expected words on the 860 × 180 screenshot and placed the internal address finding on its line. This is a smoke test and does not estimate production OCR accuracy. In a small local run, 64 analyses of the 14,259-byte raster took about 0.18 s, one OCR pass took about 0.16 s, and the Python process peaked at about 21 MiB RSS. Peak memory for the OCR child, maximum-size rasters, and realistic handwriting remain unmeasured. Tesseract can run on a CPU without a GPU. Benchmark adverse cases in the isolated pilot before setting worker sizing or throughput quotas.

Both workflow files passed actionlint. Jekyll production output matched main after normalizing XML timestamps and sitemap ordering. It excluded the visual tooling and synthetic private marker. The existing article and all eight dimension pages were preserved. Use the optional pinned dependency only in the private worker or synthetic test environment.

```bash
python3 -m venv /tmp/dbb-visual
/tmp/dbb-visual/bin/pip install --require-hashes -r scripts/requirements.txt -r scripts/visual_intelligence/requirements.txt
PYTHONPATH=scripts /tmp/dbb-visual/bin/python -m unittest discover -s scripts/tests
```

- **C.3** — An authorized adapter can map source IDs, original digests, candidate perceptual matches, and image regions to its private relationships. Retain method version and revision, and keep perceptual matches distinct from verified equality. Convert regions to the registry's typed image-region locator. Never infer rights from a duplicate or a collection membership.
- **C.4** — Pass a safe raster candidate as bytes under a validated parent revision and page or slide locator. Preserve both the source container locator and child raster coordinates in the private adapter. C.5 has no PDF or Office parser and relies on a separately isolated renderer. C.6 can provide a frame with timestamp lineage under the same authorization model.
- **C.7 and later** — Establish trusted caller and retention policy, isolation, approved binaries and language assets, and recovery before live use. Keep proposal generation, classification, and publication separate. No registry schema, authenticated workflow, layout, or dependency file shared with other phases changed.
