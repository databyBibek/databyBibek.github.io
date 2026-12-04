# Consolidated platform acceptance tracker

Status terms are scoped to the acceptance criterion. **Verified** means measured locally. **In progress** means a verified local implementation with open software work. **Pending** means a software capability still needs implementation. **Blocked** identifies a separate authorization or external dependency.

| Requirement | Status | Verified acceptance evidence | Open software or external dependency |
| --- | --- | --- | --- |
| Ingest document and multimedia formats | In progress | Twelve synthetic sources across eight knowledge dimensions. Plain text, Markdown, CSV and JSON run through the actual extractor. OCR and video transcript observations enter the same registry and retain typed provenance. Native FFmpeg and Tesseract pass separate regressions. | Mixed-media scenario injects OCR and transcription observations. Verified model execution, more complex container handoff, and offline diagram interpretation are pending. Live sources require explicit scope and identity approval. |
| Normalize, classify and enrich | In progress | Unit-local preview evaluated 11 usable units and classified seven. Four remained unclassified. Two uncertain units stayed held. Existing V3 and semantic fixture tests passed. | A representative held-out semantic evaluation, taxonomy proposal review, and richer enrichment UI remain pending. Production inference requires separately approved models and isolation. |
| Detect duplication, track revisions and relationships | Verified locally | Exact byte duplicate suppressed, restricted item held throughout, changed source held until separately granted rights, and conflicting notes inferred without resolving the disagreement. | Broader relationship review and corrections UI remain pending. |
| Plan and generate grounded drafts, visuals and SEO | In progress | Real editorial proposal and provenance-fenced handoff generated the routing draft from the newer source revision. Browser verified the new text came from the stored draft. Existing visual scaffold and metadata tests passed. | Extractive generation is verified. Original lessons, independently verified claims beyond exact excerpts, rights-cleared diagrams and SEO release integration remain pending. |
| Studio, review, visual editing and media | In progress | Real authenticated browser saved and approved the fixture revision. Existing visual Markdown round-trip, media descriptor and private catalog tests pass. | Broader round-trip support, media derivatives, source browsing and role-aware content management are pending. |
| Explicit owner action and confidentiality | Verified for local rehearsal | Unauthenticated activity access denied. Browser approval was followed by a separate owner confirmation. The synthetic endpoint validates the one designated fixture, current review and owner session. Package integrity, rollback, concurrency and revocation are covered by regressions. | Live identity, independent real evidence and release rights are blocked pending authorization. The existing loopback app has no production publisher. |
| Public website, search and learning relationships | Verified for current catalog | Ordered network and enterprise-printing paths resolve to existing categories and article. Article links back to its path. Browser verified desktop, tablet and mobile, plus existing public navigation and consent checks. | Richer catalog, broader recommendation ranking and staged-to-public synchronization remain pending. |
| Master Content Index and publication history | In progress | Private staged index verifies package bytes against the release ledger. The release rehearsal advances a local destination pointer atomically and rejects stale synchronization. | External destination, public index reconciliation and public revision history remain pending. Actual publish and deployment require owner authorization. |
| Automation, activity and recovery | In progress | Five synthetic ticks covered duplicate, transient failure, backoff, recovery, held input and authorized new revision. Authenticated Activity Logs show committed history and aggregate outcomes. | Persistent worker scheduler, append-only review audit, richer operational telemetry and target environment validation remain pending. |
| Backup and integrity | Verified for local rehearsal | Encrypted two-store fixture recovery, integrity and cross-store checks, modified ciphertext rejection and stale-budget reconciliation passed. | Complete production media-state backup and target host recovery require implementation, approved identities, storage and independent drill evidence. |

## Reproduction

Use the [local visual review instructions](LOCAL_VISUAL_REVIEW.md) to start the public site. For browser acceptance, start three fresh visual demo workspaces on unique loopback ports with the same synthetic secret in `DBB_VISUAL_DEMO_SECRET`. With Playwright installed, run `node scripts/editorial_dashboard/test_platform_acceptance.cjs http://127.0.0.1:4000 /tmp/dbb-acceptance-images http://127.0.0.1:8767 http://127.0.0.1:8768 http://127.0.0.1:8769`. An optional `CHROMIUM_PATH` selects a locally installed browser. Each browser modifies only its own disposable fixture workspace.

The fixture bench ran five fresh local database scenarios, including draft preparation. Median elapsed time was 119.6 ms, with a range of 112.8–126.1 ms. This measures the bounded unit-local fixture on the development machine. It excludes browser, native media decoding and model inference.

The local report does not establish production readiness. Review the remaining software first. Host authorization, approved region and cost ceiling, production OAuth and scopes, resource isolation, backup and restore validation, production schedules, and a separately authorized owner-controlled release destination are subsequent decisions.

On the follow-up checkpoint, Source Library gained a synthetic-only relationship review. The actual browser confirmed the conflict at desktop, tablet and mobile. This verifies the relationship exists. It does not endorse either source claim. The revision number of the review history prevents another editor from replacing a newer decision, and the synthetic metadata and review endpoint remain owner-only.

The [durable offline scheduler](OFFLINE_SCHEDULER.md) verifies persisted due times, exact-revision claims, capacity, bounded retries, terminal outcomes, restart and loss-of-acknowledgement recovery. It has an explicitly invoked fixture runner and an authenticated read-only Studio queue with fixed audit events. OS and cloud schedules remain disabled.

The local audit follow-up verifies that returning a reviewed draft preserves its submit, approve and return events. A private synchronization journal supports rebuilding a missing preview pointer from the exact reviewed revision. The authenticated Studio distinguishes entries synchronized to the private index. Public Master Content Index synchronization is still a separate requirement.

## Encrypted platform recovery and Master Content Index checkpoint

| Requirement | Status | Evidence | Remaining work |
| --- | --- | --- | --- |
| Three-store encrypted recovery | Verified on synthetic state | Scheduler and source revisions, current Studio and historical journals, media raster and descriptor, index history and budget restored. Integrity, foreign key, cross-store lineage and ciphertext checks passed. Interruption cleaned up the disposable workspace. | Production activation protocol, independent credential and budget reconciliation data, host backup retention and off-site storage. |
| Restoration safety | Verified on stale synthetic state | Snapshot containing withdrawn rights and approvals was quarantined. Revoked work stayed held, an expired authorized lease recovered without duplicate work, and consumed budget remained exhausted. | A trusted real grant and revocation source and independently authenticated usage floor. |
| Private index and discovery | Verified for rehearsal | Stable article ID and canonical URL across correction, archive and rollback. Browser owner synchronization and archival at three viewport sizes. Tested metadata scope, sensitive SEO, stale pointer detection and interrupted atomic replacement. | Real destination reconciliation and updated public discovery artifacts. |
| Educational visuals | In progress | Reviewable fixed conceptual motifs render to PNG. Authenticated browser shows the synthetic preview with alt text and rejects anonymous reads. | Verified automatic diagram interpretation and rights-cleared public derivative release. |
| Semantic evaluation | In progress | Deterministic V3 baseline is reproducible without a model. It abstained on all 24 held-out examples and correctly classified all eight continuity examples. | Evaluate a reviewed model separately. The baseline result is not a semantic score or a production accuracy claim. |

The native FFmpeg and OCR regressions still pass. The integrated audio scenarios use transcript fixtures, and PocketSphinx now has a separate native synthetic regression. Broader transcription validation, native diagram interpretation, original educational lessons with independent claim verification, expanded visual editing and accessibility evaluation, and the publication-stage project book remain open software work.

## Intelligent knowledge and editorial checkpoint

The latest [intelligent editorial milestone](INTELLIGENT_EDITORIAL.md) verifies private, source-revision-bound taxonomy decisions, injected semantic relationship suggestions that preserve duplicate and conflict decisions, and original lesson wording accepted by an independent synthetic citation verifier. Chromium exercised taxonomy verification and the private lesson before enrichment review, owner-controlled release and index rehearsal. Native diagram-label OCR reached the registry with typed regions and uncertainty. General visual interpretation, generalized claim evaluation and higher-quality semantic model selection remain pending. See the current native ASR and static model results below. The held-out deterministic benchmark reports zero of 18 eligible labels recalled, zero of 24 covered, and undefined precision because the model made no assignments.

## Master-instruction development checkpoint

| Requirement | Status | Current evidence and scope |
| --- | --- | --- |
| Public library filtering | Verified locally | Dimension selection and text search use existing public article metadata. Chromium checks the matching and empty states. No new routes were added. |
| Saved revision comparison | Verified locally | An authenticated owner compares the previous and latest saved draft revisions, with keyboard focus moved to a labeled region. The comparison uses text-only rendering and does not modify revisions. Existing restore and exact approval remain separate. |
| Illustrated documentation and owner review | In progress | An editable development edition now records the implementation, a rendered architecture, actual screenshots, history, recovery, commands and gaps. This is not the final platform book. |
| Overall software completion | In progress | Existing model-free V3 held-out coverage remains zero. Broader private library and cross-format editing, reviewed offline speech and semantic models, generalized claim and diagram verification, broad accessibility evaluation, and a protected real publication destination remain open. |

Owner acceptance can begin with the [Intel MacBook preview](LOCAL_VISUAL_REVIEW.md). Try the baseline public routes, the dimension filter, private source/queue/index controls, and saved revision comparison. Confirm that discarding or restoring a draft requires an explicit choice. Test no private data or sample output in public artifacts. Review limitations before commissioning. Production requires separate approvals for site hosting and TLS, real OAuth and least-privilege Drive scope, inference workloads, production timers, backup key custody and public release.

## Native speech, model comparison and private inquiry checkpoint

| Requirement | Current status | Actual evidence | Remaining scope |
| --- | --- | --- | --- |
| Offline timestamped transcription | Verified for pinned Linux runtime and synthetic speech | PocketSphinx produced nine correct words for the regression, with ordered spans mapped to the exact source revision. Across three generated sentences there were six word edits in 24 reference words. | Independent timestamp accuracy benchmark, diverse speech, Intel MacBook artifact, production isolation. The broader lifecycle still uses injected observations. |
| Model-backed semantics and related knowledge | Verified model execution, insufficient classification coverage | Hash-pinned static embeddings classified zero of 24 held-out examples. Separate pair evaluation recorded precision 3/3, recall 3/8 and coverage 3/11. | Improve held-out classification without compromising conservatism. Semantic duplicate confirmation remains open. |
| Private inquiry management | Verified in synthetic Studio | Authenticated desktop, tablet and mobile browser processed a fixed inquiry from new to reviewed to archived. Durable state and append-only events reject stale updates. | No live intake, outgoing communication, retention policy or channel integration. |
| Illustrated project book | In progress | Editable book now assembles the narrative and 17 substantive engineering appendices with rendered diagrams and actual screenshots. | Add evidence as pending local software and future approved commissioning are verified. |

See [offline model reproduction](OFFLINE_MODEL_ACCEPTANCE.md). Native model and synthetic recognition results are independent of existing production classification and publishing authorization.

## Isolated website and accessibility follow-up

| Requirement | Current status | Evidence | Remaining scope |
| --- | --- | --- | --- |
| Recoverable website synchronization | Verified for disposable native Jekyll rehearsal | Exact privately staged HTML routes, approved display title and SEO title, noindex metadata, manifest matching, concurrent drift rejection and archive removal all passed. | Live destination, deployment rollback and real Master Content Index synchronization. |
| Visual code editing | Verified for lossless supported fences | Chromium preserved a language-tagged Markdown fence and saved a code-text edit without changing its delimiters. Visual editing also supports canonical pipe-table cells, preserves alignment markers and holds ragged or ambiguous structures without discarding their Markdown. | Richer table operations, links/media editing and cross-engine validation. |
| Website and Studio accessibility | Verified for an automated mobile subset | axe-core 4.10.3 detected two issues, fixed the dimension breadcrumb contrast and keyboard reachability of wide tables, and reported zero violations across seven rescanned states. | Manual assistive-technology and broader screen coverage. No claim of WCAG conformance. |

## Visual references and release digest follow-up

| Requirement | Current status | Evidence | Remaining scope |
| --- | --- | --- | --- |
| Visual links and media | Verified locally for the supported Markdown subset | Chromium verified desktop, tablet and mobile round-trips, an inert link edit and rendering of an authenticated 600-pixel synthetic private raster. An anonymous context was denied the same asset. | Broader Markdown constructs, richer media selection and cross-engine interaction. |
| Website and Studio accessibility | Verified in Chromium automated subset | 33 axe-core scans at three viewport sizes reported zero violations after fixing the Categories description contrast and distinguishing Privacy links with underlines. Keyboard activation of the skip link focused the main landmark. | Manual assistive-technology review and Firefox/WebKit execution. This does not establish WCAG conformance. |
| Offline embedding quality | Model evaluated, production disabled | Original pair holdout precision 3/3 and recall 3/8. The six-pair boundary holdout exposed three false links before the written-quantity guard and two afterward. Final boundary precision 1/3 and recall 1/2. Classification coverage stayed 0/24 on the independent holdout. | Reliable semantic deduplication, reviewed transformer artifacts and broader representative evaluation. |
| Independent claim evidence | Verified for a conservative offline sentence verifier | Exact cited sentences pass. Altered measurements, inserted negation, partial claims, missing citations and conflicting citations are held. | Paraphrase entailment, evidence completeness and independent factual verification require further review. |
| Website and index rehearsal | Verified for native disposable Jekyll | Rendered body, canonical route, SEO metadata and manifest are compared with the private staged release. Fault injection detected altered text, corrupt manifests and concurrent archival. A fresh run rebuilt the approved snapshot. | Protected production destination and real index synchronization require separate approvals. |

## Owner acceptance follow-up

| Requirement | Verified outcome | Remaining acceptance |
| --- | --- | --- |
| Claim verification | Nine independent synthetic cases exercised factual values, a superficially similar statement, quantifier changes, negation, contradictions, paraphrase abstention and an abbreviation boundary. | Evidence completeness, supported paraphrases and independent real-world factual review. |
| Offline model | Measured rank-one and rank-five retrieval. Category retrieval was 2/18 and 4/18, with 0/24 classification coverage. The boundary relation benchmark still has two false links. | Approved alternative model and independent review corpus. |
| Native speech | Linux decoder, six local clips, four voices and seeded noise. Ten edits over 49 reference words. All 53 returned spans passed revision and timing-bound checks. | Realistic consented speech, independently aligned timestamps and Intel macOS runtime. |
| Recoverable preview | Unexpected generated files are rejected before the manifest or pages can be accepted. Rebuilding returns to the durable staged snapshot. | A protected destination and real index remain separate commissioning work. |
| Owner accessibility and cross-engine | [Intel MacBook checklist](LOCAL_VISUAL_REVIEW.md#owner-acceptance-checklist) covers keyboard, VoiceOver, zoom, Safari and Firefox. | Complete the manual checklist and engine runs on a machine with those runtimes. |
