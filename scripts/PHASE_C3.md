# Phase C.3 — Private relationships and continuous enrichment

## Scope and interfaces

C.3 builds on the scoped SQLite registry merged in PR #5. Use `EnrichmentRegistry` for relationship operations alongside the existing intake API. Call `assess_pair` for two authorized revisions or two authorized units. Use `propose_relationship`, then `review_relationship`, for sourced editorial decisions. The prototype compares explicit candidate pairs and requires no all-pairs scan, network call, classifier run, or new dependency.

The reference model covers sources, revisions, units, collections, existing publication records, and proposed learning-series targets. Relationship kinds cover exact and near duplicates, related knowledge, shared projects, supporting and supplementary material, revision and correction, supersession, conflict, prerequisite, learning-series links, and potential article enrichment. Each edge stores a creation timestamp, algorithm version, optional score, and append-only evidence and validation events. Machine inference, editor proposals, verified evidence, and rejection have distinct statuses. Confidence is a comparison score rather than a truth or authorization decision. Provider lineage and authoritative exact fingerprints or identical unit text can produce verified technical facts. Corrections, supersession, and project claims require a separate sourced review. A correction never overwrites either revision.

`create_collection` issues a stable private identifier for a project or subject. Membership is explicit and records addition, removal, time, and evidence. A source-level membership cites a specific source revision or unit. Folder and filename similarity carry no automatic authority. A collection can hold heterogeneous source references as reviewed format adapters become available.

`register_publication` links private references to existing stable article IDs, revision identifiers, and canonical root-relative URLs. An existing canonical path cannot be changed through this API. `propose_article_action` records private proposals to create or revise an article, extend a series, add illustrations, propose a category, hold a case, or skip redundant material. The collection and source evidence must remain readable. Series targets are provisional stable IDs under D01–D08 and require later editorial validation. Proposal rows have no execution path.

`record_classification` appends an explicitly reviewed decision against the current approved taxonomy and classifier version. It supports an unclassified or ambiguous outcome without a category. A reviewer may cite an earlier classification and its supporting evidence when reusing an approved category. The initial extraction record remains intact, and its original classification state stays available through the intake API. Use `classification_history` for reviewed decisions. Inference assigns no category and never alters the public taxonomy.

## Enrichment decisions and limits

Authoritative SHA-256 and MIME equality on eligible completed or duplicate revisions extends the C.1 exact-fingerprint behavior. It does not move or merge records. Exact text equality for two extracted units establishes only equality of the stored unit text. Extracted revision text can be incomplete, so rendition equality is handled as a near-duplicate inference even after Unicode and whitespace normalization.

The lightweight provider uses case-aware token trigrams, exact Jaccard similarity, and containment for additions. Near-duplicate proposals need high overlap and matching substantive paragraphs, which limits false matches caused by reused templates. Ordered numeric, operator, or negation changes in overlapping text produce a conflict candidate. Alternate wording with substantial overlap can yield a complementary candidate. One-sided containment with appreciable new material yields an additional-information candidate. A known source revision provides verified lineage and can be flagged as an update. A low-overlap, sufficiently long pair can suggest a new-topic candidate **relative to that comparison**. A catalog-wide novelty or correction judgment still needs broader evidence and review. Sparse, uncertain, or oversized renditions can abstain.

Pairwise scanning is bounded to approximately 200 KB of stored text per side, with an additional cap on paragraph comparisons. It operates within the local transaction so rights and provenance remain consistent. A future high-cost provider should use an isolated compute stage and recheck authorization before persisting results. The replaceable `SimilarityProvider` interface currently has a deterministic local implementation. B.3 remains disabled in production. Keep future providers offline and approval-gated.

## Synthetic comparison

The labeled fixture has 13 pairs with four near-duplicate expectations. It includes formatting changes, light editing, additions, numerical and negation changes, boilerplate, unrelated content and insufficient text. Approximate methods here use an illustrative 64-entry shingle MinHash at 52/64 agreement and a 64-bit shingle SimHash at Hamming distance at most eight. These sketches were evaluated as candidates for future retrieval. Direct, guarded comparisons were selected for the small explicit-pair workload.

| Duplicate decision method | Correct duplicate calls | False positives | Precision | Wall time per pair |
|---|---:|---:|---:|---:|
| NFC and whitespace-normalized SHA-256 | 2/4 | 0 | 2/2 | 0.01 ms |
| Token-set Jaccard at 0.80 | 4/4 | 2 | 4/6 | 0.05 ms |
| 64-entry MinHash | 4/4 | 3 | 4/7 | 2.11 ms |
| 64-bit SimHash | 4/4 | 3 | 4/7 | 0.91 ms |
| Guarded trigram comparison | 4/4 | 0 | 4/4 | 0.07 ms |

Guarded comparison emitted no edge for 4/13 cases. That includes two uncertain pairs and two relative new-topic candidates. A separate 64-edge local run wrote the comparisons in 0.116 s and added 77,824 bytes of SQLite pages. Timings are synthetic, exclude extraction and network, and do not establish production precision. Raw normalized fingerprints would cost 32 bytes each, 64-entry MinHash signatures 512 bytes, and 64-bit SimHash signatures 8 bytes before database overhead. C.3 computes only transient text features and persists private relationship evidence. Consider sketches for candidate retrieval once authorized scale measurements justify an index.

## Migration, privacy, and rollout

Schema v2 adds relationship and evidence-event tables, collections and membership events, publication and publication-revision anchors, article proposals, and classification review history. Typed relationship endpoints are serialized private references validated by the API in the same transaction. Internal evidence history and canonical reference tables have SQLite foreign keys. Existing registry schemas and data remain intact.

A v1 registry upgrades in one transaction, including its version stamp. A failing migration rolls back its tables and version. Test rollback covers injected migration failure and reopening previously saved version-one evidence. Before a real upgrade, take a consistent encrypted backup, test its restoration, and coordinate workers at one schema version. A post-upgrade application rollback requires the pre-upgrade backup and a plan to preserve or intentionally unwind later additions. Reopening a v1 backup with C.3 applies the migration again. Keep backup media inside the authorized private boundary.

The relationship API checks authorization, availability, and provenance before use. Links, membership and scores grant no processing or publication rights. Revocation hides inaccessible relationships and evidence projections. Safe links can still be reviewed through their authorized endpoints. The database remains in owner-only private storage, outside Git checkouts and public artifacts. The prototype relies on trusted local callers and existing clearance records. It adds no identity provider or runtime role separation.

No Drive access, cloud provisioning, semantic activation, public taxonomy changes, article generation, or publishing occurred. V3, WIF, and Jekyll production paths remain unchanged. The next approval gate is a reviewed encrypted private pilot, with authorizer evidence, backup and restore drill, bounded storage, and permission isolation before any live intake or relationship processing.
