# Phase C.6 · Private audio and video evidence

## Implemented

`media_intelligence` is an opt-in local library. A trusted caller supplies authorized bytes, a stable source and revision, and an existing owner-only scratch directory outside Git checkouts. Opening a session sniffs the container signature, forces the matching FFprobe demuxer, and validates duration and stream limits. It preserves exact SHA-256 of the original bytes. Whitelisted container output includes duration, stream index, codec, dimensions, audio sample rate, channels, and a stream interval when available. Source container tags and native diagnostic text stay outside the return values.

Process steps produce a mono 16 kHz, signed 16-bit PCM WAV window or a representative PNG frame. Audio windows are bounded, and frames are evenly spaced interior seek anchors. A frame anchor records the requested source time, while seek precision depends on the decoder. Audio preserves its requested source window and actual sample count. Source timing, discontinuities, encoder delay, and audiovisual synchronization need independent review before use as precise evidence. The first eligible audio and video streams are processed. Embedded cover art is skipped. The session rejects inputs with unavailable or invalid duration. It does not certify every unselected frame or track.

`Progress` returns one artifact and its next checkpoint. Store both atomically inside the approved private boundary before acknowledging the step. Reopen the same revision to resume against the verified original fingerprint and plan hash. That hash covers the extraction version, resource policy, and ordered steps. Checkpoints must contain an exact prefix of the plan. Before reusing checkpoints across native tool upgrades, pin and approve the toolchain and invalidate affected plans as part of upgrade policy. A session is designed for one serial consumer. Scratch files are removed on context exit and child failure. Host or orchestrator hard kills can leave private scratch files. A future private worker needs a quota and an orphan-recovery routine on the approved private volume.

## Speech and future knowledge representation

The `LocalTranscriber` contract takes a bounded PCM chunk and reports text and timing relative to that chunk. C.6 validates ordering, range, confidence, and text limits and maps each utterance to the original source timeline. All results require review, including high-confidence output. Provider exceptions become fixed error codes. A synthetic stub exercised the contract. No verified speech model or offline recognizer binary was available. No transcript was produced from a real speech model, and no model artifact was downloaded.

| Evidence | Future private mapping |
|---|---|
| Transcript segment | Preserve source revision, stream, timestamp range, provider and model revision, text, confidence, and uncertainty. |
| Technical demonstration | Group reviewed transcript intervals and representative frames under a source revision. Any technical claim requires evidence. |
| Representative frame | Store artifact and seek anchor privately. Pass approved bytes and source provenance to a later C.5 adapter for visual processing. |
| Related document or project | Link reviewed C.3 collection and evidence IDs in a separate integration layer. Filename or model similarity grants no association or rights. |
| Uncertain text or visuals | Preserve evidence and uncertainty without assigning a category, generating a claim, or publishing. |

The branch depends on no C.3, C.4, or C.5 implementation. A future C.1–C.3 adapter can record media locators against the claimed source and revision through the existing private contract. The worker must recheck the upstream revision and authorization. The checkpoint is a private processing record. Use namespaces to distinguish original, audio rendition and frame digests. Keep any future publication derivative and approval in the separate publishing boundary.

## Local tools and licensing

- FFmpeg and FFprobe 7.1.5 on Debian x86-64 were tested. Verify exact binaries and compiled codecs on a future approved host. FFmpeg upstream is generally LGPL-2.1-or-later with optional GPL components. The tested Debian build enabled GPL components. Review the build and redistribution terms before packaging it. [FFmpeg legal](https://ffmpeg.org/legal.html)
- whisper.cpp is a candidate local CPU transcription runtime under MIT. Verify pinned model artifacts, model licensing, memory, latency, and transcription accuracy on an approved host before implementing an adapter. [whisper.cpp](https://github.com/ggml-org/whisper.cpp)
- Vosk is a streaming and lower-resource candidate. Its toolkit is Apache-2.0 and model terms vary. Compare accuracy on relevant accents and technical language using an approved fixture set. [Vosk toolkit](https://github.com/alphacep/vosk-api) · [Vosk models](https://alphacephei.com/vosk/models)

The media library adds no Python package or credentials. Focused tests skip native fixtures when FFmpeg tools are unavailable. The fixtures use the tested build's MPEG-4/AAC, FLAC, MP3, Vorbis and VP8 encoder support. A different build must provide equivalent test tooling.

## Resource and confidentiality boundaries

Limits default to 32 MiB per input, 15 minutes of duration, eight streams, 4096 pixels on either video axis and at most 4096×2160 total pixels, four frames per source, and 640 pixels on either output axis. Audio windows default to 30 seconds. Each child has a ceiling of 1 GiB virtual memory, ten CPU seconds and fifteen wall seconds. Use serial workers under approved job-level concurrency and disk quotas. Operators may tighten these limits. A local synthetic five-second 720p MPEG-4/AAC fixture used 872,110 input bytes and produced five artifacts. Probe took 0.118 seconds and total elapsed processing took 0.845 seconds. Maximum child RSS was 77.8 MiB including fixture generation. These local figures exclude transcription and backup and vary with source and codec.

The worker uses a curated forced demuxer, local-file protocol only, disabled MOV external references, and bounded probe reads and outputs. Native error details are suppressed and workers receive a minimal environment. PCM is rewrapped without tags. RGB PNG is reduced to image-critical chunks. Faces, voices, screen content, physical layouts, and intellectual property can still be present. Keep originals, temporary copies, and derivatives private. This prototype does not provide a host sandbox. Production approval requires patched native tools, an egress-denied runtime with a read-only worker image, no credentials or unrelated mounts, and separate private and publishing identities. No private source or external AI service was used. Original or derivative media cannot be published by this component.

## Verification

Seven focused tests cover format handling, metadata suppression, source provenance, timings, hashes, input and duration limits, scratch cleanup, timeouts, checkpoint resume and rejection, and opt-in transcription validation. The complete Python regression suite and workflow lint passed. Production-mode Jekyll output matched main after normalized XML timestamps and sitemap ordering. The public build excluded the media module and synthetic media artifacts.
