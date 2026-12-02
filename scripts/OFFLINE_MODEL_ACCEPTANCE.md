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
