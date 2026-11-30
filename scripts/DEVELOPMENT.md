# Knowledge pipeline development

## Phase A and Step 53.13

Use Python 3.12. From the checkout, use a virtual environment and install the pinned classifier dependency.

```bash
python3 -m venv /tmp/dbb-knowledge-venv
/tmp/dbb-knowledge-venv/bin/python -m pip install -r scripts/requirements.txt
PYTHONPATH=scripts /tmp/dbb-knowledge-venv/bin/python -m unittest discover -s scripts/tests -v
```

Pull request CI runs the synthetic suite without Google authentication. Shared read-only API calls retry up to three times on transient HTTP or transport errors. Extraction still fails the batch if a supported document cannot be processed. The word audit attributes the extraction-to-segmentation delta to heading words kept as metadata, omitted table-of-contents words, and added table separators. Consolidation validates the resulting body, hashes, source group, and ordering. Inline objects are counted in extraction and remain outside word accounting.

## Taxonomy and classification

The Jekyll-facing `categories` arrays still hold the original display labels. The adjacent `category_metadata` mapping records each category's stable ID and scope and can include aliases and references to related category IDs. The eight dimensions share one taxonomy version. Keep IDs stable across copy changes. Increment each dimension's version together when taxonomy metadata changes. The protected taxonomy test fixture records permanent dimension slugs and existing category ID-to-label mappings. Append newly approved category identities to the fixture when adopting them. Category totals and the exact taxonomy version may grow.

The editorial hierarchy is Dimension → Category → Subcategory → Learning Series → Article. An optional category's `subcategories` mapping uses category-prefixed subcategory IDs. Each entry can have a `learning_series` mapping keyed by subcategory-prefixed series IDs, with an ordered `articles` list of stable article IDs. Phase B classifies at category level. Editorial planning and real subcategory, series, and article assignments belong to later phases. Existing post categories and archive anchors are preserved. To list a post on a dimension page, set its `dimension` to the dimension ID and `knowledge_category` to the stable category ID. The layout also accepts the display label for existing front matter.

### Phase B.1 classification

The first authenticated shadow run classified 43 of 326 units (13.19%), with 2 ambiguous and 281 unclassified. The existing pipeline reported 301 units under 300 words and a 105.95-word mean. These aggregates suggest short inputs are common. They do not identify why individual units abstained. Rule v1 required five points for eligibility, while a single body label scored four and a single body alias scored three. Only 32 categories had aliases. The old synthetic set favored recognizable headings and did not reflect these constraints.

Rule v2 uses the following evidence:

- Match whole, normalized phrases in individual text lines and headings. Add curated technical phrases, product variants, and abbreviations across all 98 categories. A distinctive phrase can qualify on its own. Most single body words are weak. Repetition and nested matches in the same field add no evidence.
- Score the local section heading and body independently. The immediately enclosing heading can corroborate strong body evidence. A document title or leaf tab can boost confidence when both local sources support the same category. It does not break a ranking tie.
- For units of at most 120 words, allow nonempty fragments under a generic heading to inherit from their immediate topic heading when local evidence agrees or is absent. A typed leaf tab can support a short fragment only when the fragment has matching local evidence. Never inherit across tabs, documents, unknown intermediate headings, or neighboring units. Conflicting strong headings and bodies, independently supported mixed sections, and close candidate scores abstain.
- Keep confidence bounded, with stricter caps for inferred results. Confidence conveys strength of evidence alone and has no publication role. Output reports fixed aggregate reason codes, per-dimension totals, and outcome counts split at 120 words. The separate consolidation summary still uses its original 300-word threshold.

Consolidation merges structurally adjacent siblings. A unit can therefore contain different topics, even when its parent is shared. Classification evaluates the preserved section paths and bodies separately and abstains when their topics conflict. Segmentation, consolidation, unit IDs, hashing, and provenance are unchanged. Consider a separate review of section or chunk boundaries only if the new aggregate diagnostics show mixed sections are a material source of abstention.

On the same 34 production-pattern synthetic cases, v1 classified 6 units and got 1 label correct. V2 classified 22 and got all 22 correct, with 3 ambiguous and 9 unclassified. Coverage rose from 17.65% to 64.71%, precision from 16.67% to 100%, and abstention fell from 82.35% to 35.29% on these development fixtures. They cover all eight dimensions and were used to develop the rules. Real production precision requires a private labeled evaluation. The second authenticated shadow run measured V2 production coverage at 61/326. The completed production comparison is summarized below.

## Phase B.3 local semantic prototype

See the [model evaluation, private validation protocol, and benchmark](PHASE_B3.md). The prototype is optional, disabled by default, and replaceable through the embedding interface. It uses synthetic inputs. The authenticated production workflow runs V3 independently and neither loads semantic models nor installs semantic dependencies. The permanent [Project Vision](../PROJECT_VISION.md) governs taxonomy evolution, multimodal intake, original knowledge protection and subsequent phases.

## Phase B.2 topic-aware comparison

The authenticated workflow now compares the original unit-level scorer with a topic-aware overlay using the same units. See [Phase B.2 architecture and private validation protocol](PHASE_B2.md) for the metadata trace, eligibility rules, and production follow-up.

## Authenticated shadow workflow

The existing manually dispatched **Google Cloud Authentication Test** workflow accepts a `classify` boolean, defaulting to false. When enabled, it adds classification to the processing job after successful consolidation. It uses the existing WIF identity and read-only scope. The job emits aggregate status, primary-dimension counts, fixed reason codes, and length-bucket counts. Per-unit results are held in memory. The workflow uploads no classification artifacts and has no repository write permission.

Run the shadow check only from a ref authorized by the existing federation policy and through the approved workflow. Use the 326-unit cohort for paired evaluations and verify the word audit and preservation checks before comparing results. If the development ref is outside the WIF trust conditions, use the normal review and release process without broadening the identity policy. Authenticated V1–V3 production shadow tests are complete.

| Deterministic rules | Classified | Ambiguous | Unclassified | Coverage |
|---|---:|---:|---:|---:|
| V1 | 43 | 2 | 281 | 13.19% |
| V2 | 61 | 8 | 257 | 18.71% |
| V3 | 61 | 8 | 257 | 18.71% |

The observed counts measure coverage. Independently labeled production precision and semantic production evaluation remain pending. Hugging Face and the tested alternate artifact route were blocked by the runner. Respect those restrictions. Use only an approved route for verified model artifacts. Any later private semantic evaluation requires a separate approval, egress-denied inference with read-only pinned assets and resource limits, and no Drive or publishing credentials in the inference worker.

## Phase C private registry and intake

See the [Phase C implementation and storage assessment](PHASE_C.md) for the synthetic-only registry API, incremental state transitions, storage choices, and C.3–C.7 design. The authenticated shadow workflow still uses V3. See [Phase C.3](PHASE_C3.md) for the relationship graph, enrichment comparisons, and migration. Private registry deployment and live intake need separate approval.

## Consolidated Phase C integration

Install the optional, hash-locked `scripts/requirements-phase-c.txt` in a clean CPython 3.12 environment for the combined synthetic suite. Local FFmpeg, FFprobe, Tesseract and its reviewed English pack exercise native tests when installed. The authenticated workflow keeps its existing dependency set. See the [integration report](PHASE_C_INTEGRATION.md) for typed handoffs, private runtime gates, and the dependency-aware plan for D through I.

## Subsequent work

Phase C infrastructure proceeds independently of semantic research. C.1–C.2 establish private local registry and incremental-intake foundations. Additional formats, enrichment history, and private recovery follow after separate validation. Keep unclassified and ambiguous knowledge privately with its stable identity, revision, provenance, and decision history. Allow reprocessing when evidence, taxonomy, or classifier versions change. Intake and preservation must succeed without an assigned category. Editorial planning and the Master Content Index follow in Phase D. Article generation, confidentiality validation, isolated publication, and scheduled operation follow in that order. Production publishing and paid services require explicit approval.
