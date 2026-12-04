# Offline model and owner inquiry acceptance

## Speech runtime

The Linux x86_64 Python 3.12 wheel for PocketSphinx 5.0.4 was downloaded from the package index and matched its published SHA-256. The package declares a BSD license and ships the bundled English model; no paid provider or production adapter was activated. The adapter runs its worker in a separate pinned interpreter, with a 20-second PCM input limit and bounded wall time, CPU, address space and output. The controlled run invokes only the local bundled decoder. Production still needs an independently reviewed egress-disabled worker boundary and platform-specific dependency validation.

Install the reviewed wheel in a separate virtual environment with `python -m pip install --require-hashes --no-deps -r scripts/semantic-locks/pocketsphinx-linux-cp312.txt`. Set `DBB_POCKETSPHINX_PYTHON` to that environment's absolute Python path for the optional native test. The existing FFmpeg must include Flite. The current hash is for Linux x86_64. Intel macOS needs a separate compatible reviewed artifact and runtime verification.

Word spans use PocketSphinx decoder frames. The existing transcription layer offsets them into source playback time and marks them for review. The test reads actual synthetic speech and verifies offsets and source identity. A one-run engineering check synthesized three sentences using FFmpeg Flite at 16 kHz. The word-edit counts were 0/9, 2/7 and 4/8, with local decoder wall times of 0.975 s, 0.922 s and 0.869 s. The topology and backup wording showed typical recognition errors. This small generated-voice cohort is not a timestamp accuracy benchmark or production guarantee. Validate additional voices, accents, noise, domain vocabulary, and time-aligned references before relying on results.

## Measured model-backed semantics

The existing hash-pinned spaCy `en_core_web_md` wheel was evaluated locally. Run `PYTHONPATH=scripts python -m semantic_benchmark --static /path/to/verified.whl --relationships` inside its reviewed environment. On the 24-example classification holdout, the model and hybrid both abstained on all 24. Neither recalled an eligible label. On the separate 11-pair related-knowledge cohort, the lexical route made no suggestions. Static embeddings made three correct suggestions for eight expected related pairs, with precision 3/3, recall 3/8 and coverage 3/11. A numeric contradiction remained a conflict. These are controlled discovery results and do not establish semantic duplicate detection. No scoring thresholds or production classifier changed.

## Studio inquiry records

The existing owner session and CSRF-protected write path expose a synthetic private inquiry view. Reviewing and archiving create append-only, revision-checked events. Unauthenticated reads remain blocked, and mutation is enabled only in the loopback review fixture. The public portfolio offers no route that submits, sends or captures an inquiry.

## Resume

The [acceptance tracker](PLATFORM_ACCEPTANCE.md) distinguishes verified local software from production gates. A reviewed Intel MacBook ASR artifact, held-out timestamp references, a more capable semantic model and approved real inquiry identity/data policy remain independent workstreams.

## Reproducible multi-voice and retrieval checks

```sh
PYTHONPATH=scripts python scripts/speech_benchmark.py /absolute/path/to/approved/pocketsphinx/python
PYTHONPATH=scripts python scripts/semantic_benchmark.py --static /path/to/reviewed/en_core_web_md-3.8.0-py3-none-any.whl --relationships --retrieval
```

The speech check synthesizes six clips across four Flite voices, including a seeded noise variant. The pinned Linux decoder returned 53 timed segments for 49 reference words with 10 word edits (20.4%) in 6.428 seconds. The recovery clip had 7 edits over 8 words. The clean network clip had zero edits for both tested voices and the noisy variant had one. The check verifies monotonic non-overlapping source spans, source revision and provisional review status. It does not measure alignment to independently timed words, natural accents or performance on Intel macOS.

Static embeddings produced held-out category retrieval of 2/18 at rank one, 3/18 at rank three and 4/18 at rank five. Corresponding dimension retrieval was 5/18, 9/18 and 14/18. Classification coverage remained 0/24, and the relationship boundary set had two false links at precision 1/3 and recall 1/2. Both the low category ranking and false relationships rule out promoting this model or lowering its threshold. The next model comparison needs reviewed offline assets and independently labeled test material.
