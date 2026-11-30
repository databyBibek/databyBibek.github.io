# Phase B.3 — Local semantic knowledge intelligence prototype

## Decision

Retain independent V3. The supplied production result is 61/326 classified, 8 ambiguous, and 257 unclassified. V3 added zero assignments over v2. Only 26 of 704 reported headings and 3 of 50 leaf tab names were recognized, and 24 tabs lacked structural headings. Those observations justify testing body-based semantic matching while retaining section and occurrence boundaries. Whether semantic inference will improve accuracy remains an open question.

Phase B.3 adds an optional, disabled-by-default research component with a replaceable provider interface, a synthetic-only benchmark, and two offline adapters. The existing authenticated workflow has no semantic imports, model installation, additional permissions, or automatic taxonomy and publishing integration.

## Model comparison and evidence limits

| Candidate | License and profile | Relative resource and technical considerations | Evidence in this environment |
|---|---|---|---|
| all-MiniLM-L6-v2 | Published as Apache-2.0. English, 384 dimensions, 6 layers, mean pooling, typically 256 tokens. | About 23M parameters or 92 MB of FP32 weights before runtime overhead. Lowest expected CPU cost of the three. General sentence similarity is a useful baseline for paraphrases. Shorter context and domain abbreviations need testing. | Reviewed upstream documentation and adapter contract. Actual artifact and precise snapshot license unavailable. |
| BGE-small-en-v1.5 | MIT in upstream documentation and FastEmbed manifest. English, 384 dimensions, 12 layers, CLS pooling, 512 tokens. | About 33M parameters or 132 MB FP32 before overhead. Retrieval-oriented candidate for similar technical categories. Query instruction and exported pooling must match model guidance. Quantized variants require separate digest and quality evaluation. | Reviewed documentation. Actual artifact and precise snapshot license unavailable. |
| E5-small-v2 | Published as MIT. English, 384 dimensions, 12 layers, masked mean pooling, 512 tokens. | About 33M parameters or 132 MB FP32 before overhead. Trained for retrieval and suited to comparing a technical note with a category description. Uses `query:` and `passage:` prefixes. Score ranges and category margins need independent calibration. | Reviewed upstream description. Actual artifact and precise snapshot license unavailable. |
| Explosion static vectors from spaCy `en_core_web_md` 3.8.0 | Official wheel metadata is MIT. Embedded vector source is CC0 according to its bundled source license. The wheel also lists upstream licenses for other components. | 33.5 MB download, 24 MB vector array, 300 dimensions. Known words contribute via mean pooling. Out-of-vocabulary terms and word order are lost, and related technical categories can tie. | Official GitHub release pinned by SHA-256. Only the array and row map are read. The wheel is neither installed nor executed. CPU resource and quality observations are measured below. |

The network returned Forbidden for Hugging Face and the tested alternate model storage. Artifact access prevented inference with all three transformer candidates. Their resource rankings are engineering estimates. Runtime and RSS remain unmeasured. Do not choose a winner on that basis. Respect the runner's network policy and use only an approved artifact acquisition route. Review the exact upstream license and third-party notices once a candidate snapshot can be acquired. The ONNX adapter requires a 40-character immutable revision, expected license and pooling scheme, and SHA-256 pins for both graph and tokenizer. This branch includes no placeholder approved transformer checkpoint.

Sources [Sentence Transformers models](https://github.com/huggingface/sentence-transformers/blob/main/docs/sentence_transformer/pretrained_models.md), [FlagEmbedding](https://github.com/FlagOpen/FlagEmbedding), [E5](https://github.com/microsoft/unilm/tree/master/e5), [spaCy model release](https://github.com/explosion/spacy-models/releases/tag/en_core_web_md-3.8.0).

## Prototype and controlled abstention

- Build 98 category profiles and eight dimension profiles dynamically from the public taxonomy. Category profiles use labels, scope definitions, and representative example concepts from curated aliases. Category count is data-driven. Dimensions can inform ranking without making a broad dimension match sufficient for any category.
- Embed bounded body windows independently. Compare cosine similarity, category margin, and cross-dimension margin. Require agreement across windows. Local headings can corroborate or veto an already eligible body match. They cannot classify a sparse body. Explicit visual references, token overflow, and unusable evidence abstain.
- Preserve v3 classifications, ambiguities and weak local decisions. A separate hybrid result can fill an eligible v3 abstention. Thresholds here are a fixed experimental operating point, not calibrated confidence. A no-fit outcome may represent genuine novelty, a missing source, generic material, incomplete extraction, or weak model evidence. It is never a taxonomy or editorial approval.

## Measured synthetic results

The fixed held-out set contains technical paraphrases, similar domains, mixed content, negatives and an incomplete visual reference. It is separate from profile construction and the development set. The continuity set checks unchanged deterministic decisions on explicit terminology. These are developer-authored synthetic examples. Independent blind production labels are pending.

| Set | Method | Category precision | Dimension precision | Coverage | Abstention |
|---|---|---:|---:|---:|---:|
| Development | V3 | undefined | undefined | 0/10 | 10/10 |
| Development | Static or hybrid | 1/1 | 1/1 | 1/10 | 9/10 |
| Held-out paraphrases | V3, static or hybrid | undefined | undefined | 0/24 each | 24/24 each |
| Continuity | V3 or hybrid | 8/8 | 8/8 | 8/8 | 0/8 |
| Continuity | Static alone | 1/1 | 1/1 | 1/8 | 7/8 |

On the held-out set the static provider produced 22 close-category outcomes, one close-dimension outcome, and one visual-reference abstention. It did not improve held-out coverage and is unsuitable for adoption at this operating point. Precision is undefined when no assignment is made. Thresholds stayed fixed. The resource workload repeated short synthetic notes to reach 326 units. Production coverage remains unmeasured. On Linux x86-64 the static setup took 1.06 s, profile indexing 0.07 s, v3 0.22 s, and hybrid increment 0.42 s for the repeated workload. Full process peak RSS was 248 MiB, user CPU 2.27 s, and system CPU 0.45 s. These are one-run measurements, including shared interpreter/provider overhead in RSS. Transformer consumption remains unmeasured.

## Runtime and isolation

Optional CPython 3.12 wheel locks pin dependencies and SHA-256 hashes. Linux x86-64 resolved ONNX Runtime 1.32.0. A real CPU runtime smoke test passed using a generated synthetic token graph, padding and masked pooling, and rejected a modified graph. Intel macOS 13 x86-64 resolved the locked ONNX Runtime 1.23.2 wheels in a cross-platform dry run. Native execution on Intel macOS is unverified. Newer tested ONNX Runtime releases lack Intel macOS wheels. Review the older runtime and actual hardware compatibility before accepting that target. GitHub's Linux x86-64 runners have a compatible wheel target. The current workflows do not install semantic dependencies. PyPI's version-specific metadata returned no published vulnerability entries for the 61 reviewed lock package/version pairs. That check cannot prove the native runtime, model graph, or transitive dependencies are safe.

Only the CPU provider is enabled. The adapter uses verified local bytes for the single-file graph and tokenizer. It has no model-hub lookup, native custom-op registration, pickle loading, or model repository code execution. The adapter calls ONNX Runtime’s telemetry-disable API. The native library still emitted a device-ID initialization warning in the smoke test. A network syscall trace for that synthetic run observed no IP sockets, and this observation does not replace OS-level isolation. Tokenizers still brings network-capable dependencies and model files pass through a native parser. Before processing private data, provision the pinned public artifacts in a credential-free build stage, verify license, revision and hashes, and run the reviewed inference process in an egress-denied sandbox with read-only verified model files, least privilege, and local per-job resource limits. Run read-only acquisition under the existing approved WIF identity in a separate boundary. Keep private transfer and temporary storage inside the approved environment. Keep Drive and publishing credentials out of inference. Use GitHub-hosted CI for synthetic inputs. Private inference requires a separately approved boundary with verified isolation. Never publish raw text, embeddings, per-unit results or identifiers in artifacts, logs or caches.

To reproduce the static benchmark, obtain the official wheel for the pinned release from its GitHub release page. The adapter verifies it before use. Install the locked dependencies in a clean Python 3.12 environment.

```bash
python3 -m venv /tmp/dbb-semantic
/tmp/dbb-semantic/bin/pip install --require-hashes -r scripts/requirements.txt -r scripts/semantic-locks/static-linux-cp312.txt
PYTHONPATH=scripts /tmp/dbb-semantic/bin/python scripts/semantic_benchmark.py --static /path/to/pinned-model.whl --workload
```

For transformers, install the matching ONNX lock and supply the reviewed JSON manifest with `model`, `revision`, `license`, `model_sha256`, `tokenizer_sha256`, and `output`. Put `model.onnx` and `tokenizer.json` next to the manifest. The exported output must contain a token-level tensor with the configured model's pooling convention. Run the same synthetic command with `--onnx /path/to/manifest.json`. Do this only after verifying a real pinned snapshot. No candidate manifest is approved in this branch.

## Private evaluation and architectural compatibility

Rerun v3 and each independently reviewed candidate against the same fixed 326-unit cohort when private execution is approved. Stratify a blinded sample by added predictions, prior accepted assignments, ambiguities, abstentions, dimension, and representative topic. Have authorized reviewers label category, dimension, ambiguous/indeterminate status and source sufficiency independently of scores. Include separate judgments of publishability and knowledge kind. Reconcile disagreements within the private boundary and report paired aggregate deltas, coverage, precision for added and existing assignments, abstention, and sampling uncertainty. Freeze provider-specific thresholds on development samples and preserve a held-out topic partition. Keep individual labels and evidence private. Measure throughput, latency, peak memory and disk for each model on Linux and the intended Intel host. No production quality or model selection has been established.

The prototype consumes text and a usability flag. Future Phase C extractors should produce an immutable evidence record keyed by source file revision and content hash with typed locators, extraction method/version, extraction quality and rights markers. Its text projection can carry OCR, transcripts, diagram descriptions or structured facts to the same interface. Retain original assets and locators in the private authoritative store. Never pass raw private assets, credentials, or source locators to a semantic provider. Unsupported or uncertain extraction remains a hold.

Keep exact deduplication and revision tracking separate from semantic candidate retrieval. Phase C can index private evidence by revision and model fingerprint, compare content hashes and likely neighbors, and retain relationships across formats. Phase D can adjudicate equivalent, complementary, superseding, conflicting or novel evidence against existing articles and learning series. Article revisions preserve canonical URLs and history. Retries must be idempotent. Use semantic matches for triage. Require a separate decision before changing or publishing an article.

The profile loader supports catalog growth without changing stable IDs. A synthetic 99th category was accepted and rendered by the existing dimension page in a temporary Jekyll build. Future proposal validation should compare normalized names, aliases, scope text and semantic neighbors, require independently grounded technical novelty, and validate naming, rights and confidentiality. Allocate permanent IDs under existing dimensions, never reuse an ID, keep historical classifications bound to taxonomy and model versions, and publish only the approved catalog projection. Preserve immutable version history and support rollback. The prototype makes no catalog writes. See the [permanent project vision and roadmap](../PROJECT_VISION.md) for original knowledge protection, multimodal intake, professional identity and engagement, and phase boundaries.

After B.3 integration and phase approval, Phase C infrastructure can proceed independently of semantic research. The private library must preserve unclassified and ambiguous evidence, its provenance and revision, and its classification history so that new evidence or a reviewed classifier or taxonomy can trigger reprocessing. No model decision is required for intake or preservation.
