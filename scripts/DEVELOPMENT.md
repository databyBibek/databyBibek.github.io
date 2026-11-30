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

The Jekyll-facing `categories` arrays still hold the original display labels. The adjacent `category_metadata` mapping records each category's stable ID and scope and can include aliases and references to related category IDs. The eight dimensions share one taxonomy version. Keep IDs stable across copy changes. Increment each dimension's version together when taxonomy metadata changes.

The editorial hierarchy is Dimension → Category → Subcategory → Learning Series → Article. An optional category's `subcategories` mapping uses category-prefixed subcategory IDs. Each entry can have a `learning_series` mapping keyed by subcategory-prefixed series IDs, with an ordered `articles` list of stable article IDs. Phase B classifies at category level. Editorial planning and real subcategory, series, and article assignments belong to later phases. Existing post categories and archive anchors are preserved. To list a post on a dimension page, set its `dimension` to the dimension ID and `knowledge_category` to the stable category ID. The layout also accepts the display label for existing front matter.

The classifier evaluates category labels and curated aliases against parent headings, section headings, and section body text. The matching unit is a full normalized phrase. Independent signals can raise a score, while repeating a phrase contributes no extra weight. Scores below five abstain. Candidates within one point of the top candidate produce an ambiguous result. A decisive result has up to two scored secondary categories. Static related-category links are taxonomy metadata. The confidence score is an evidence heuristic and has no publication role. Taxonomy scope notes guide rule maintenance and fixture labeling.

The labeled synthetic evaluation covers all eight dimensions, ambiguity, and abstention. Results measure those fixtures only. Before using labels in editorial decisions, evaluate them on separately labeled examples, measure precision and abstention by dimension, and review overlap cases privately.

## Authenticated shadow workflow

The existing manually dispatched **Google Cloud Authentication Test** workflow accepts a `classify` boolean, defaulting to false. When enabled, it adds classification to the processing job after successful consolidation. It uses the existing WIF identity and read-only scope. The job emits aggregate status and primary-dimension counts. Per-unit results are held in memory. The workflow uploads no classification artifacts and has no repository write permission.

Run the shadow check only from a ref authorized by the existing federation policy and through the approved workflow. Inspect the aggregate word audit alongside the supplied 326-unit production baseline. If the development ref is outside the WIF trust conditions, use the normal review and release process without broadening the identity policy. Production shadow results and production classification precision are pending.

## Subsequent work

Phase C will add private revision checkpoints, incremental intake, duplicate detection and additional formats. Editorial planning and the Master Content Index follow in Phase D. Article generation, confidentiality validation, isolated publication, and scheduled operation follow in that order. Production publishing and paid services require explicit approval.
