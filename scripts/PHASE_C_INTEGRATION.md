# Consolidated Phase C.3–C.7 and H.1 integration

## Branch history

One merge from main at `808e01d` preserves each original development commit and its history.

| Phase | Branch | Commit | Scope |
|---|---|---|---|
| C.3 | `development/phase-c3-enrichment` | `f744f10` | Private relationships, review history, project collections and publication anchors |
| C.4 | `development/phase-c4-document-extraction` | `2ba9dba` | Bounded document extraction and private typed results |
| C.5 | `development/phase-c5-visual-intelligence` | `9882130` | Raster validation, image analysis and local OCR |
| C.6 | `development/phase-c6-media-intelligence` | `0b23f12` | Media probing, bounded audio and frames, checkpoints and transcription contract |
| C.7 | `development/phase-c7-infrastructure-design` | `55605bf` | Private infrastructure design only |
| H.1 | `development/phase-h1-professional-marketing-design` | `24b6500` | Professional and commercial design only |

## Integrated implementation and validation

The C.4 projection binds provider, source ID and revision to the current intake lease. It retains original-byte SHA-256 where available, the extractor and projection versions, heading levels, table rows, spreadsheet addresses and formulas, page and section positions, line ranges, structured field paths, and slide shape positions. The private registry extends its typed locator payload. Existing SQLite tables and schema version stay intact. New payload types require compatible code, so a rollback to older code still needs a reviewed restoration plan. A rendition with material review flags produces uncertain evidence. This projection neither reads upstream material nor completes a lease. The registry still verifies authorization, current revision and lease ownership before accepting the result. A worker must independently check rights and revision before fetching or extracting. Keep the original structured rendition and its review flags within the approved private boundary if retained.

The visual and media contracts preserve their own processing checks. A PNG frame carries a source revision and a seek anchor. Its bytes can be analyzed through C.5 after distinct visual authorization. The caller retains the frame's seek provenance and keeps private representations separate from public derivative approvals. A seek anchor is approximate and conveys no claim about a precise decoded frame timestamp. Documents that signal OCR or embedded media remain eligible for a later authorized extraction or rendering step. This integration adds no production adapter or renderer.

Use a clean CPython 3.12 environment with `pip install --require-hashes -r scripts/requirements-phase-c.txt`. The optional lock includes the unchanged base dependencies plus the document and image packages. FFmpeg, FFprobe and Tesseract are local reviewed executables. The base synthetic workflow can skip cases that require optional dependencies. Keep the authenticated workflow and V3 classifier on their current code. B.3 semantic inference stays disabled.

All 84 Python tests passed with optional dependencies available, including the three new integration tests. The suite covers SQLite migration rollback and retry, stale and revoked claims, duplicate and relationship history, incremental unchanged scans, unclassified and uncertain evidence, typed document handoff and media frame authorization. Both workflows passed actionlint. Production Jekyll output matched main after normalizing XML timestamps and sitemap order. Chromium verified Octal Network navigation, the existing article relationship and canonical URLs across four desktop and mobile viewports. Analytics acceptance, rejection and withdrawal passed with analytics requests stubbed. The public build excluded all private tooling, design docs, test media, and synthetic private markers.

## Readiness by stage

| Stage | Status | Work remaining |
|---|---|---|
| V3, stable website and WIF workflow | Existing production paths preserved | Maintain separate approved operations. |
| SQLite and private registry | Implemented and synthetic-tested | Durable encrypted host, independent backup and restore, trusted authorization audit, monitored leases, workload sizing. |
| Relationship and enrichment | Implemented and synthetic-tested | Private candidate retrieval at scale, reviewed source corrections, semantic near-duplicate evaluation if approved. No automatic rights or category promotion. |
| Documents and intake handoff | Implemented and synthetic-tested | Authorized real-source adapter, source revision checks, live read-only Sheets and Slides, richer PDF and Office rendition fidelity, approved OCR routing. |
| Image and audiovisual processing | Implemented and synthetic-tested | Runtime isolation, approved binary and model provenance, handwriting and advanced vision verification, rights-cleared assets, private scheduling and checkpoint storage. |
| Transcription and advanced inference | Provider contracts only | Verified offline speech and vision models with separate evaluation. B.3 does not gate registry or editorial foundations. |
| C.7 and H.1 | Design only | Hosting, budgets, contact, commercial services, consent changes and public releases require distinct approval. |

## Minimum private production architecture

Begin with the C.7 single-worker text-pilot design after approval. Use one persistent private Linux VM with two vCPUs, 4 GiB RAM and 40 GiB of encrypted attached storage. Keep SQLite, its journal and bounded scratch on that volume. Add a separate encrypted and versioned backup destination and verify restoration before admitting private sources. Separate the read-only Drive intake identity, credential-free and egress-denied extractors, private backup identity, and eventual public release identity. Apply bounded queues, memory, CPU and storage limits, sanitized metrics, and recovery drills. Scale to about 8 GiB RAM and 80 GiB storage for periodic media after capacity tests. Keep production semantic inference disabled. Use PostgreSQL only if measured concurrency or recovery requirements justify the migration.

C.7 estimates **USD 32–40/month** for a text pilot and **USD 63–78/month** for periodic media. They are illustrative and no provider quote, region, free allowance, egress or tax was verified. Before provisioning obtain approval for a dated quote and spending limit, host and archive location, encryption and retention policy, scoped keyless Drive access, and a backup/restore drill. The [C.7 design](PHASE_C7.md) covers assumptions and alternatives.

## Dependency-aware roadmap

| Phase | Scope and dependencies | Independent work |
|---|---|---|
| D | Define reviewed links between private knowledge, taxonomy proposals, learning series and canonical public article IDs. Use C.3 evidence and retain source revisions and abstentions. Defer any Master Content Index access changes to separate approval. | Synthetic editorial schemas and fixture evaluation can proceed alongside C.7 architecture review, F threat modeling and H design validation. |
| E | Create grounded private drafts from D editorial plans and typed C evidence. Model or service use needs its own review and approval. Preserve evidence references, uncertainty and visual rights. | Synthetic draft formats and offline model evaluation can proceed while D finalizes contracts. |
| F | Establish independent rights and confidentiality policy, credible source checks, technical validation and accessibility. Test release denial for uncertainty, reconstructable details and private markers. | Define F policy and test fixtures alongside D and E. A real validation gate depends on their artifact contracts. |
| G | Release only F-approved public derivatives through a separate identity, preserving permalinks, versions, reversibility and retraction. | Develop sandboxed synthetic release tests before approval. Live output requires C.7 readiness and F approval. |
| H | Implement an approved profile, portfolio, contextual inquiry and consent-aware measurement. Owner controls contact, proposals and commercial commitments. | Accessibility and public-only design tests can proceed independently. Live intake, analytics, campaigns and public derivatives require their own approval and F/G controls. |
| I | Introduce controlled scheduling, retries, monitoring and recovery. Automate approved private operations. Require an explicit, authenticated owner publication action for each reviewed revision. | Synthetic interruptions, restore tests and incident exercises can proceed alongside C.7/F. Live operation depends on readiness and approvals. |

This branch contains no future-phase implementation and grants no infrastructure, publication, IAM, credential, model or private-source approval.
