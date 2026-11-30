# Phase B.2 — Topic-aware classification shadow evaluation

## Starting evidence

On the same 326-unit production input, the original rule classified 43 units (13.19%) and rule v2 classified 61 (18.71%). V2 recorded 8 ambiguous and 257 unclassified units. Of the 257, 230 had no recognized evidence and 27 had context only. Of the 281 short units, 226 remained unclassified. Preservation checks passed.

| Dimension | Rule v1 classified | Rule v2 classified |
|---|---:|---:|
| D01 | 6 | 19 |
| D02 | 5 | 15 |
| D03 | 10 | 5 |
| D04 | 12 | 9 |
| D05 | 5 | 11 |
| D06 | 0 | 0 |
| D07 | 5 | 2 |
| D08 | 0 | 0 |

These are net counts. Without paired decisions and independent labels, they cannot identify individual migrations, precision changes, or actual corpus composition. V1 treated ancestor labels as strong category evidence. V2 favors section-level evidence and can abstain when section topics disagree. A replay using the historical revisions on three synthetic notes demonstrated that changing from an ancestor-dominated decision to a local-body decision can move D03 to D06, D04 to D08, or D07 to D02. That mechanism is verified on those examples. Its production contribution is unknown. The new hierarchical fixtures also classify D06 and D08 when evidence supports them. No dimension quota is used. Zero coverage in those dimensions could reflect corpus composition, cue gaps, or missing structure.

## Metadata trace and verified limits

| Stage | What survives | What can be lost or misread |
|---|---|---|
| Extraction | Document title, nested tab name path, tab ID, text blocks and named heading styles | Styled top-level paragraphs become the heading backbone. Visually styled text with no named heading style is plain text here. Table and table-of-contents headings count as extracted headings without driving the main heading stack. Inline objects are counted and their contents are unavailable to text classification. |
| Segmentation | Source document title and ID, tab path and ID, label path from the heading stack, section order, and content hash | Untitled preambles can have no heading. Skipped heading levels shorten the observed path. Heading labels omit the occurrence identity and level. Identically named headings at different positions can look identical downstream. |
| Consolidation | Source document and tab metadata, ordered segments, per-section paths, section content, and hashes | The parent grouping uses text labels and structural adjacency. One unit can span multiple distinct topic sections. The original 326-unit cohort remains the comparison boundary. |
| Rule v2 | Unit-level title and leaf tab, complete section heading paths, and section body content | Only the immediate heading and the leaf tab are used for local inheritance decisions. Tab fallback needs one recognized leaf-tab topic and matching weak local evidence. Ancestor fallback needs a short, nonempty fragment under a recognized immediate topic with a generic child heading and consistent evidence across all its sections. |

The production reasons `inherited_heading: 0` and `corroborated_tab: 0` show that neither fallback won. A tab can corroborate a direct result whose reason remains `direct_evidence`. In v2, `no_evidence` means the scorer found no usable local cue or recognized context it considered. It can still have a physically present title, tab or heading. `context_only` means a source of contextual evidence was recognized but didn't yield an eligible decision. Neither reason identifies why the actual source has that shape.

The new aggregate stage counts distinguish metadata absence, generic or unmatched names, numbered generic headings, skipped heading levels, upstream recognition outside v2's nearest context, preserved section occurrences, and corroboration of accepted results. The baseline unclassified reasons are broken down by these features. The topic pass reports whether a candidate had a verified scope, a body-backed anchor, adjacency, overlap, conflicting evidence, or insufficient fragment text, and which baseline reason was promoted. These counts are intended to determine which hypotheses apply in production. They have only been exercised on synthetic inputs so far.

## Topic comparison design

The segmenter optionally records source heading block offsets in an in-memory map keyed by the existing segment ID. A topic scope consists of one document, one physical tab and one heading occurrence. Exact heading occurrences can share context across their own chunks. A named parent can include immediate generic children, including numbered generic labels. One additional named parent-child edge is allowed when the labels share at least two substantive terms and are distinct. There is no cross-tab or cross-document propagation and no global textual title matching.

Rule 3 overlays rule v2 on the **same units**. The scope must have an independently classified anchor whose body alone and body-plus-heading agree. Conflicting categories or ambiguous section evidence veto the scope. Only baseline-unclassified short units can be promoted. Existing classifications, ambiguities and weak local decisions are preserved. Every target section must fall inside the same scope and have an original adjacent anchor in source order. Each must share at least two substantive terms with that anchor, covering at least half the target's substantive terms. Inferred results never become anchors. Inference is disabled for sparse and explicit visual-reference fragments and capped at a lower confidence. This is still a heuristic. Verified source boundaries and corroborating words reduce risk, but neither establishes that a label is correct or that the fragment is publishable.

The word audit, segment and unit IDs, section order, content, grouping, taxonomy and provenance stayed intact. The stage also counts inline-only paragraphs and sparse or visual-reference abstentions. Those are signals for private editorial review. Text-only analysis cannot reliably distinguish all nontechnical, incomplete or image-dependent units.

## Synthetic and implementation validation

Eight synthetic tabs use document extraction, segmentation and consolidation to generate an anchor, an eligible fragment and an unrelated fragment per dimension. They are development fixtures, not independent examples. The suite also covers duplicate headings and tab names, document boundaries, an explicitly named sibling with duplicated body text, topic conflicts, no chaining, numbered headings, visual and unrelated fragments, unchanged units, and aggregate privacy.

| Metric on 24 hierarchy units | Unit-level v2 | Topic-aware v3 |
|---|---:|---:|
| Precision among classified | 8/8 | 16/16 |
| Coverage | 8/24 | 16/24 |
| Recall among labelable | 8/16 | 16/16 |
| Abstention | 16/24 | 8/24 |

The original 19-case and 34-case v2 evaluations also passed. Production-mode Jekyll output matched main, with XML timestamps and sitemap order normalized. Both workflows passed actionlint.

## Private production validation protocol

1. Via the approved WIF workflow on a trusted ref, run both classifiers in memory on one fixed document revision. Verify the previous 326-unit and preservation baseline before interpreting coverage, and record a revision reference only in the approved private environment. Publish aggregate counts and reasons only. Do not dispatch on an untrusted ref, change IAM, or store raw samples in Actions logs, caches, or artifacts.
2. Within the existing authorized private data boundary, select all new promotions if feasible. Independently sample unchanged classifications, ambiguities and abstentions, stratified by length, context availability and model outcome. Include scopes with repeated labels and apparent images or missing material. If independently reviewing the v1-to-v2 shifts, privately sample old D03, D04 and D07 assignments that changed and D06/D08 candidate material. Sample by topic or tab to avoid over-representing duplicate neighboring fragments.
3. Have two authorized reviewers label units without model predictions. Provide just enough private source context to judge the unit. Record the correct category or acceptable set, insufficient evidence, mixed topics, and separate article suitability. Reconcile disagreements privately. Keep source excerpts and the sample-to-source mapping only in the approved environment. No external AI service is needed.
4. Report paired coverage and abstention on the full cohort, precision and uncertainty on the labeled samples, and precision for new promotions separately. Weight strata if reporting a global estimate. Report missed labelable units and false inheritance across boundaries. Suppress fine-grained cells that could identify source material. Tune only on separate examples or a separate topic partition. Keep Phase C behind review of these results.

No authenticated production run was performed for this implementation. Production gains and accuracy remain unverified.
