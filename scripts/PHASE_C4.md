# Phase C.4 — Universal document extraction

## Scope and interface

`DocumentExtractor` is an offline in-memory adapter for authorized callers. It accepts bytes plus a provider, opaque source identifier, and verified revision, then returns private structured blocks, typed locations, review flags, an extraction version, and an exact SHA-256 of local source bytes. Source files, filenames, excerpts, and intermediate results stay inside the caller's approved boundary. The library emits no logs, modifies no source, and has no publishing or classification integration.

PDF and ZIP signatures take precedence over extensions. Open XML packages must declare one supported main document part, and parsed parts must match the expected type. UTF-8 text is checked for binary control characters and structured grammars. Filename and MIME hints help distinguish text families with no reliable magic signature, including code, configuration, Markdown, and single-column CSV.

| Format | Supported output and provenance |
|---|---|
| PDF | Extracted reading-order page text and bookmark headings with page number. Direct page images and selected multimedia annotations are flagged. Image-only pages are flagged for OCR. Empty pages without direct images are flagged for review. |
| DOCX | Main body paragraphs, heading styles, document-section and block positions, and table rows and cells. |
| XLSX | Workbook order, sparse A1 addresses, sheet ranges, shared and inline strings, stored values, and formula text as separate fields. Formulas and cached results are held as source evidence. |
| PPTX | Slide order from presentation relationships, title placeholders, visible text shapes, tables, slide and shape positions. |
| Plain text, Markdown, code and configuration | UTF-8 text and source line spans. Markdown headings and fenced literals are preserved structurally. Complex Markdown remains source text, including its table markup. |
| CSV, JSON and XML | Quoted CSV records and physical line span. JSON field paths, scalar types and original numeric lexemes. XML element occurrences, attributes and text, with DTDs and entities blocked. |
| Google Sheets and Slides | Read-only reader protocols with synthetic adapters, revision matching, bounded output, typed sheet or slide provenance, and no claim of a raw-byte digest. No authenticated adapter is configured. |

Existing Google Docs extraction and its authenticated workflow are outside this implementation. No registry, taxonomy, website or C.3 changes are required.

## Security and limitations

Default bounds are 8 MiB input, 2 MiB per parsed XML part and structured text input, 24 MiB declared ZIP expansion, 1,024 ZIP members, 100:1 member expansion ratio, 200 pages or slides, 10,000 blocks, 30,000 cells, and one million output characters. Archives are never unpacked to disk. Traversal, symlink or ambiguous member names, encryption, declared macros, ActiveX parts and unsupported compression are rejected. Referenced worksheets and slides must resolve to the appropriate internal package parts. External relationships are ignored or rejected. Files, code, macros, formula expressions, remote links and document instructions are never executed. Parser failures return fixed error codes.

PDF parsing runs through a POSIX subprocess with a wall-time watchdog, a 512 MiB address-space ceiling, an 8 CPU-second soft ceiling and core dumps disabled. Only its bounded result passes back to the caller. Document-supplied JavaScript, attachments and media remain inert and may be flagged. These controls bound this prototype. A production pilot still requires an egress-denied worker, a filesystem boundary, resource quotas, reviewed native dependencies, and source authorization before any read.

PDF layout, inferred tables, form rendering, graphic-only or nested image analysis, and OCR are outside the supported extraction surface. DOCX header and footer material, deeply nested tables, Excel display formatting, and PowerPoint animation and linked objects need separate handling. Legacy OLE Office files are held as legacy or possibly encrypted. Media parts are flagged without decoding. Strict Open XML or other package variants outside the implemented profiles should go to review.

The optional lock pins pypdf 7.2.0 (BSD-3-Clause) and defusedxml 0.7.1 (PSF license). All remaining modules use the Python standard library. A Linux synthetic timing run averaged about 109 ms per one-page PDF, including subprocess startup, and 0.14 ms per tiny DOCX. The benchmark process saw approximately 25 MiB peak RSS in the parent and largest PDF child. These numbers describe the fixtures alone.

## Integration

- **C.1–C.2:** Call only after authorization and a verified lease. Recheck the original revision around extraction. Record the engine version and original-byte digest. The consolidated branch adds an explicit document-to-registry projection with section, line, field and slide-shape locators. Existing registry tables stay intact. See the [integration report](PHASE_C_INTEGRATION.md).
- **C.3:** Pass only authorized typed renditions through the private registry. Unit equality and document-byte equality have separate meanings. Google-native snapshots need a separately versioned rendition fingerprint if needed.
- **C.5 and C.6:** Route review flags to separately approved image, OCR, or multimedia work. Convert only authorized pages or assets in the private environment, preserve page and part provenance, and retain uncertainty flags. C.4 returns no decoded visual or media output.

Install the optional lock alongside `scripts/requirements.txt` to run all C.4 tests. Base CI can skip the PDF and XML cases when their optional packages are absent. The local full run exercised all cases. Use synthetic fixtures and a temporary private location for any authorized adapter integration tests.
