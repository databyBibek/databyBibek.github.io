# Phase C.1 and C.2 — Private registry and incremental-intake foundations

## Decision and scope

Use SQLite through the Python standard library for the single-host prototype. The provider and repository contracts live in `private_library/contracts.py`. `SQLiteRegistry` is one implementation. An intake caller reconciles a scoped snapshot from `DiscoveryProvider.discover()`. A separate trusted operator supplies processing rights per source revision. An authorized worker claims a revision, invokes the format-specific extractor, and completes or fails the lease. The repository is usable with synthetic fixtures and an owner-only temporary directory. There is no command or configured job connecting it to Google Drive, GitHub Actions, the public taxonomy, or publishing.

This phase keeps Google Drive authoritative and read-only. V3 remains the production classifier. The optional semantic prototype stays disabled. A source can be preserved with an `unclassified` outcome and a null taxonomy version. Publication authorization is a separate record and never acts as processing consent or a publication decision.

## Private schema

| Table | Responsibility |
|---|---|
| `registry` | Schema version via SQLite's `user_version`, one stable discovery scope, and its latest accepted inventory timestamp. |
| `sources` | A stable random internal ID, unique provider and file ID, availability, and foreign key to the current revision. |
| `revisions` | Unique provider revision per source, MIME type, creation and modification timestamps, optional exact SHA-256, lifecycle state, ownership, sensitivity, processing and publication rights, canonical duplicate link, extractor version, and expiring lease. |
| `events` | Ordered append-only lifecycle codes and timestamps for observations, authorization changes, claims, interruptions, failures, duplicates, and completion. Error codes are fixed. Exception text and credentials are excluded. |
| `units` | Revision and extractor-local key, private text, typed location, extraction quality, classification state, and optional taxonomy version. |

Storage for a duplicate remains a relationship to a prior completed revision, while the duplicate has its own source identity, permissions, and events. Duplicate associations grant no rights and private reads do not follow them automatically. Original files stay in Drive. The library stores extracted evidence and metadata. The [C.3 relationship and classification history implementation](PHASE_C3.md) references stable source and revision keys and appends versions while preserving prior evidence.

## Intake semantics and invariants

| Observation or action | Result |
|---|---|
| New file | Create source and revision once. A supported format starts held, while an unsupported format is recorded as unsupported. |
| Same provider revision | Keep the existing status, provenance, and rights. Fill absent metadata where possible. Reject conflicting MIME or exact fingerprints for the same revision. A completed revision is skipped. |
| New revision | Point the source at the new revision and preserve the old one. Interrupt any old claim. Require new explicit processing rights. A previously observed older revision cannot become current again. |
| Full inventory omits an available source | Mark missing without inferring deletion. Partial inventories affect only explicit observations or unavailable entries. A restored revision keeps its history. |
| Trusted explicit deletion or inaccessibility | Record that state, interrupt claims, and hold content reads. Retain all earlier records and private evidence. |
| Exact digest match | A currently accessible and authorized completed revision with the same MIME type can be linked as canonical. Test before extraction when the digest is known, or atomically at completion when first learned. No source rights are copied. |
| Failed or interrupted worker | Named errors are retryable on explicit request. An expired claim can be replaced. Late results, claims invalidated by changed availability or revision, and claims invalidated by revoked rights are rejected. |
| Extraction succeeds | Append the typed evidence and completion event atomically. A failed batch rolls back both records and state changes. |

One registry is bound to one scope. Each snapshot has a strictly increasing ordering timestamp. A worker must positively verify the leased upstream revision around extraction. Removal of authorization fences subsequent writes and reads. A registry that has not yet observed a newer upstream revision cannot detect a stale upstream read by itself. The future Drive adapter must obtain a reliable provider revision, account for pagination and scope, and distinguish confirmed deletion from ambiguous Drive access errors. Google Docs may lack an original-byte checksum. Leave the optional exact hash unset unless an authorized adapter can compute it over identical bytes. A content fingerprint for a specific export or normalization should have an explicit format and version namespace in the future. Do not treat excerpts or similarly worded documents as exact duplicates.

SQLite transactions use bound parameters and serialized write claims. The implementation assumes a trusted private caller, a single host, coordinated clocks, fixed scope and consistent extractor configuration across workers. It does not provide worker authentication, cross-host scheduling, automatic retention or purging, or encryption by itself. Permission revocation blocks future access through this API and cannot retract data already in memory. Later process isolation and policy enforcement are required.

## Storage and cost comparison

| Option | Fit | Cost and operational considerations |
|---|---|---|
| SQLite on an encrypted private disk on an approved persistent host | Recommended first durable option for a single local worker and modest concurrency. Built-in transactions and portable backups. | No extra database license or service charge. Requires an approved persistent host, encrypted filesystem, restricted accounts, private backups, and tested restore. Avoid shared or synced network filesystems for the live database. |
| PostgreSQL on an approved private host | Suitable when several workers need concurrent writes, stronger separation of roles, or remote access. The repository contract supports another backend. | PostgreSQL is open source. A host, operations, backups, and network controls still cost resources. Managed PostgreSQL may incur charges. |
| Private cloud object storage with an approved key policy | Useful for versioned encrypted backups and future media derivatives. | Access policy, region, retention, key management and restore need review. Requests, storage and egress may incur charges. A bucket does not provide SQLite locking or transactional row updates. Never upload a live database as a multi-writer coordination mechanism. |

GitHub-hosted Actions runners are ephemeral and unsuitable as the durable registry. Do not repurpose public repository files, Actions artifacts, or caches as a private store. Keep database files, journals, backups, locator data, and any future embeddings out of public builds. The prototype needs no new package, API key, service, or cloud resource. SQLite capacity depends on evidence volume and backups. Large media stays in Drive. Before scale-up, measure real volume in an approved environment and set retention and recovery objectives.

### Verification

All 46 Python tests passed, including 12 new registry tests. The tests cover revision history, late and early duplicates, partial inventories, unavailable and restored sources, authorization and path guards, competing worker claims, expiry, atomic rollback, and typed provenance. Both workflow files passed actionlint. Production-mode Jekyll output matched main after normalizing XML timestamps and sitemap order. A populated temporary database, its synthetic private marker, and registry code were absent from the public output. Existing dimension pages and the canonical article remained available.

A one-host synthetic run stored 326 authorized short units in a 733,184-byte database. Discovery took 0.013 s, individual claims and persistence took 1.43 s, and a subsequent unchanged scan took 0.012 s. These timings describe this local workload and exclude network fetches, extraction and backup overhead.

## Privacy controls and remaining approvals

The registry rejects paths under Git checkouts and requires an owner-only directory and an owner-only regular file. Symlinks, shared directories, and multiply-linked database files are rejected. Temporary SQL storage is memory-only. Keep the database and journal in the same trusted private directory on an encrypted volume for actual deployment. Filesystem permissions are local controls and do not substitute for process isolation, encryption, or a data-handling policy.

Discovery assumes the caller already has authorization to enumerate private metadata. No content may be extracted until processing authorization, ownership, and an eligible sensitivity status are recorded for that specific revision. Restricted or uncertain material stays held. The authenticated workflow and its WIF permissions are untouched. No production credentials, sources, remote adapters, or live storage were used. Add an approval-backed audit record for trusted authorizers and grant evidence before live deployment. Obtain explicit approval before provisioning storage or modifying access. A private local pilot can be proposed after review, with an encrypted backup and restore drill before accepting authorized originals.

## C.3 through C.7 interface and roadmap

- **C.3 — Enrichment and reprocessing.** Add append-only scoped relationships for duplicate candidates, related evidence, shared projects, corrections and supersession. Reference stable source revision and unit keys. Record classifier and taxonomy versions and previous outcomes. Preserve unclassified units and their locators and replay under an approved new version without forcing a category. Keep semantic similarity as optional private triage. D01–D08 stay fixed and any new category needs validated taxonomy approval. Editorial integrations for category, learning series, article and publication IDs should link to the existing records without rewriting original evidence.
- **C.4 — Structured and document adapters.** Dispatch a registry of reviewed extractors by validated MIME and file signature. Verify upstream revision and format limits. Candidates include Google Docs, Sheets and Slides read-only APIs, pypdf or PyMuPDF where licensing permits, python-docx, openpyxl, python-pptx, and standard-library text, CSV, and JSON parsers. Use bounded parsing and never execute embedded macros, code, configuration, formulas, markup, or source instructions. Add stable Google Docs tab and span locations to the initial text contract through a reviewed adapter.
- **C.5 — Visual and scanned material.** Evaluate local Pillow, Tesseract and OCRmyPDF, and reviewed geometry parsing. Typed page, slide and image-region locators retain evidence source. Keep unreviewable interpretations marked uncertain and original media private. Separate OCR and diagram interpretation from confidentiality-aware derivative creation and publication rights.
- **C.6 — Audio and video.** Evaluate local FFmpeg and approved open-source transcription tools such as whisper.cpp or Vosk. Use bounded decoding, resumable chunks, language and quality signals, and typed timestamp ranges with stable source revisions. Review exact model and codec licenses before accepting dependencies. Keep untrusted media isolated and restricted material held.
- **C.7 — Private operations.** Implement schema migrations, backup and restore drills, retention and quotas, lease renewal or progress for long work, and aggregate-only operational diagnostics. Validate the read-only adapter against approved private pilot material only after the storage, authorization, isolation, and recovery controls are reviewed. Public publication remains a later approval-gated boundary.

No paid service or external AI processing is required by the prototype. Future adapters and storage reviews are independent of semantic model selection.
