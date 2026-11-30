# Phase C.7 — Private production infrastructure and autonomous processing design

## Recommendation and scope

Use one approved, persistent Google Compute Engine VM, a dedicated encrypted persistent volume for SQLite, and a separate private object bucket for encrypted backups. Run one registry writer and one bounded processing job at a time. Start with authorized text intake on a Linux VM with 2 vCPUs, 4 GiB RAM and 40 GiB of persistent storage. Move to 8 GiB RAM and approximately 80 GiB attached storage before sustained OCR, audio, or video processing. Select the region with Bibek after checking data residency, latency, pricing and backup location.

The routine input is an upload of authorized material to a designated Drive folder. The host runs independently of the MacBook. It performs read-only discovery, authorization checks, bounded extraction, private preservation, and optional V3 classification. It retains unclassified units for later review and reprocessing. A separate public release process may eventually receive explicitly approved derivatives. This design authorizes no deployment, credentials, billing change, Drive sharing, private processing, or publication.

## Hosting and cost comparison

The estimates below use USD, a 730-hour planning month, on-demand compute, and light transfer. Provider pricing endpoints were unavailable from the review environment. **No current prices, regional availability, free-tier eligibility, or quotas were verified.** The dollar inputs are planning assumptions and the arithmetic is illustrative. Before provisioning, record a dated quote with the exact region, SKU, CPU architecture, disk and backup sizes, IPv4/egress/NAT, storage operations, key charges, tax, and currency conversion. A provider's free allowance or trial can expire or exclude required services. Credit availability is excluded from on-going cost estimates.

| Option | Planning monthly cost | Capacity, reliability, and operations |
|---|---:|---|
| Google Cloud E2 shared-core text pilot | **$32–40** | Model 2 exposed vCPUs and 4 GiB with shared sustained CPU capacity. Compute at an assumed $0.034/hour costs $24.82, 40 GiB of balanced disk at $0.10/GiB costs $4, 20 GiB of backups at $0.025/GiB costs $0.50, and assume $3–10 for controlled connectivity, light operations, and monitoring. Managed disk and identity help recovery. A single VM remains a single point of failure. |
| Google Cloud E2 dedicated allocation for periodic media | **$63–78** | Plan 2 vCPUs, 8 GiB RAM and 80 GiB disk. Compute at an assumed $0.067/hour costs $48.91, disk costs $8, and 60 GiB of backup storage costs $1.50. Allow roughly $5–20 for controlled connectivity, operations, and light monitoring. Benchmark actual OCR, transcription and video throughput. CPU allocation here means a standard VM shape, not a dedicated physical host. |
| Google Cloud Always Free candidate | **Potential $0 compute within an eligible allowance, plus unquoted extras** | Historically limited to a small shared-core instance in eligible US regions and specific disk/network caps. Around 1 GiB RAM is suitable for a synthetic scheduler or lightweight metadata validation. Allowances, eligible regions, IPv4 and NAT charges, and billing requirements are unverified. |
| Oracle Cloud Always Free candidate | **Potential $0 within allowance, plus unquoted extras** | Ampere ARM capacity, launch availability, idle reclamation, region and storage are unverified. Confirm all pinned codecs, OCR binaries and model builds on ARM64. Use this option for a pilot only after testing restore independent of the tenancy. |
| Other affordable private VM, such as Hetzner Cloud or DigitalOcean | **$12–30** for a small host with backups and connectivity | Compare 2–4 vCPUs, 4–8 GiB RAM, disk, included transfer and burst CPU. Region and vendor affect price, data location, and support. A secure keyless Drive identity path is a prerequisite. Published advertised compute rates and current transfer terms were unavailable for verification. |
| GitHub-hosted Actions | **Existing CI usage; excluded from durable-processing budget** | Hosted runner lifetime and filesystem are ephemeral. Keep synthetic CI and the existing approved read-only workflow. Sending a private SQLite file or source material to repositories, artifacts, caches, or logs is outside this design. |
| MacBook | **No incremental VM charge; electricity, storage and backup costs vary** | Useful for approved offline tests or manual fallback. Sleep, outages, travel, OS upgrades and physical access limit unattended operation. Maintain separate encrypted backups. Fence the cloud writer before restoring a copy locally. |

For backups, model compressed backup size multiplied by retention tiers. Seven daily, four weekly and three monthly distinct copies of a 1 GiB database consume at most approximately 14 GiB before object metadata and additional generations. Test actual growth. Media scratch has separate quotas and a short lifetime. Keep originals in Drive and retain derived media only for a justified purpose on approved storage. Add source/API transfer, object operations, restore egress, log retention and optional KMS key/version charges explicitly to the final estimate.

Sources for later price and eligibility verification [Google Compute pricing](https://cloud.google.com/compute/vm-instance-pricing) · [Google Cloud free products](https://cloud.google.com/free/docs/free-cloud-features) · [Cloud Storage pricing](https://cloud.google.com/storage/pricing) · [Cloud NAT pricing](https://cloud.google.com/nat/pricing) · [Oracle Always Free](https://www.oracle.com/cloud/free/) · [Hetzner Cloud](https://www.hetzner.com/cloud/) · [DigitalOcean Droplets](https://www.digitalocean.com/pricing/droplets).

## Minimum hardware and scaling triggers

| Tier | CPU/RAM/storage | Acceptance evidence |
|---|---|---|
| Synthetic commissioning | 1–2 vCPUs, 2 GiB RAM, 20 GiB disk | Repeated CI-parity tests, private-path checks and backup/restore without credentials or original inputs. |
| Text pilot | 2 exposed vCPUs, 4 GiB RAM, 40 GiB total persistent storage | One worker meets the agreed observation cadence without swap pressure, CPU starvation, or disk pressure. Keep a separate work area quota. |
| Scheduled media pilot | 2 vCPUs with sustained CPU, 8 GiB RAM, about 80 GiB persistent storage | A synthetic worst-case fixture fits the approved duration, decoded pixels, output size, scratch, CPU, memory, and job deadline. Measure before choosing a larger shape. |
| Future higher-volume media or inference | Estimate 4 vCPUs, 16 GiB and 100+ GiB; GPU is a separately justified approval | Measure representative p95 queue age, throughput and peak RSS using synthetic or separately authorized material. Keep one registry writer unless migrations prove another design. |

Media scratch depends on decoded size. Mono 16 kHz 16-bit PCM uses approximately 110 MiB per hour. Decoding 1080p RGB continuously at 30 fps would consume approximately 626 GiB/hour before framing overhead. Use bounded streaming and sparse frame sampling. Treat all estimates as workload sizing inputs. Derive each worker's hard limits from actual format and storage overhead.

Start with SQLite on a local attached volume, an owner-only directory, and one writer. Use the existing schema and lease/revision safeguards. Inspect journal mode in the deployed build and keep any journal, WAL and temporary files in the same restricted boundary. Shared or synchronized storage is unsuitable for SQLite coordination. Move to PostgreSQL when measured write contention, multi-host recovery, or independent role enforcement justifies it. Pilot the repository protocol with the same contract tests, validate IDs and revision histories during migration, and keep a controlled cutover and rollback window. A bucket can retain backup objects and authorized derivatives under a version policy. Its object semantics do not provide relational transactions.

## Trust boundaries and processing lifecycle

```text
Authorized Drive intake folder
        | read-only token, approved metadata and revisions
        v
Scoped intake process ---> Private SQLite on attached encrypted disk
        | bounded authorized job on private scratch
        v
Egress-denied extractors / optional offline inference
        | validated evidence and provenance, no network
        v
Private registry ---- SQLite consistent backup ----> encrypted private backup bucket
        |
        | later, explicit review and allowlisted sanitized package
        v
Separate release gate ---> isolated GitHub Pages publishing identity
```

1. **Identity and enrollment.** Keep the current short-lived GitHub WIF workflow on its existing trusted scope. A VM deployment needs a separately reviewed host authentication design. On Google Cloud, prefer a dedicated attached service account for intake with short-lived metadata credentials and precise Drive OAuth scope. Confirm in a synthetic authorized pilot that the VM can obtain `drive.readonly` with the intended subject and Drive access path. IAM permissions and OAuth scopes both matter. Drive sharing or Shared Drive membership is a separate authorization layer. Use an isolated intake folder, the minimum reader access and explicit revision-level processing grants. No domain-wide delegation or service account JSON keys. On another cloud, consider its managed identity federated to a dedicated Google service account only after validating claim restrictions and impersonation scope. An unverified keyless route blocks real intake on that provider.
2. **Network and administration.** Use no public inbound application endpoint. Prefer private admin access through the approved broker or IAP with MFA, short-lived authorization, OS Login, logging, and a narrowly scoped firewall. Allow outbound TLS only from components that need it. Route intake to approved Google OAuth/Drive endpoints through reviewed private access or restricted egress. Verify that the selected mode actually reaches Drive and supports DNS/TLS without broad internet access. Separate the backup destination and host update egress from parser networking. A dedicated intake process alone must reach the token path. Explicitly deny parser and inference containers access to metadata IPs and DNS, host sockets, credentials, public repositories, and outbound interfaces.
3. **Private scheduling.** Use an approved timer with a single run lock and boot recovery. Start at one inventory every 30–60 minutes with bounded API calls. Reconcile scoped snapshots and revision checks. Record elapsed time and aggregate counts. Leave partial discoveries partial. Retry temporary errors with capped exponential backoff and jitter. Respect provider retry guidance and stop after a low configurable limit. Hold malformed, unsupported, encrypted, unauthorized or repeatedly failing input with a sanitized error code. Expiring claims permit interrupted work to resume after revision and rights checks. Commit results and durable checkpoints atomically. No Drive file modifications.
4. **Private processing.** Use an independent Unix user or container, read-only parser binaries and model files, no ambient credentials, a short-lived per-job directory on encrypted local storage, and hard limits on CPU, RAM, output size, file count, duration and wall time. Use MIME and signature checks and parser allowlists. C.5/C.6 processing must keep OCR, audio transcripts and frames in that boundary. Keep B.3 semantic inference disabled. A later approved model needs pinned hashes, reviewed licenses, egress denial, and a synthetic isolation test. Local extraction output stays private and uncertain evidence remains flagged.
5. **Release boundary.** The private worker holds no publication identity. A reviewer and fail-closed validator must approve evidence, rights and a minimal payload before a future one-way handoff. Use a separate release identity scoped to the intended public repository or its Pages deployment. The package includes only allowlisted public assets and metadata. Validate archive contents and the generated site against a private-marker test. Private IDs, source paths, registry backups, embeddings, transcripts, original media and internal infrastructure details stay outside Git, Actions artifacts and caches.

Provider disk encryption with TLS to Drive and storage is the starting design, subject to the approved data policy. Require an encrypted private scratch volume, controlled swap or disabled swap, encrypted snapshots where used, separate envelope encryption for backup files, and managed key rotation. If customer-managed keys or stronger at-rest controls are necessary, plan for additional cost and test unattended key access separately from the worker. Keep decryption access and recovery material unavailable to routine processing.

## Permission matrix

| Actor | Minimum permitted access | Explicit boundaries |
|---|---|---|
| Bibek and authorized reviewer | Manage source permissions, approve material and releases, review sanitized health summaries | No automatic authorization inferred from upload, project membership, or classification. |
| Intake service identity | Read approved Drive scope and folder with short-lived tokens; write inventory and leases in private registry | No Drive edits, broader folder access, persistent keys, public repository or publish credential. |
| Extraction/inference worker | Read the authorized job's staged bytes, reviewed tools and pinned approved models; write bounded private results | No token source, metadata endpoint, Drive access, bucket access, outbound network, or direct publisher. |
| Registry writer | Apply scoped revisions, provenance, knowledge and validated relationship transactions | No billing, unrelated host administration, arbitrary data dump, or release permissions. |
| Backup writer | Read a consistent local backup; encrypt and create versioned objects in one private backup prefix | Separate from intake and publishing; no bucket admin, restore or deletion permission by default. |
| Recovery operator | Time-bound read/decrypt access to the authorized backup and approval to restore a fenced host | Test synthetic restores first; no permanent all-admin access. |
| Deployment/maintenance operator | Approved admin access via a protected management channel, reviewed package updates, scoped service restart | No routine SSH from the public network; keep maintenance identity separate from runtime roles. |
| Public release identity | Later, receive reviewed derivative manifests and write only through the approved public release path | No private registry, backup, raw Drive source, transcription, or model access. |
| CI | Synthetic fixtures, public repository checks and authorized existing WIF workflow under its current rules | No private registry persistence, private model data, or new workflow credentials. |

Protect infrastructure metadata as sensitive. Verify that shell histories, process flags, traces, core dumps, SSH command logging and crash reports never retain tokens or source excerpts.

## Threat model and tests

| Threat | Control and required acceptance test |
|---|---|
| Malicious documents, decoder bugs, archive or image bombs, model supply chain | Run untrusted formats in a bounded credential-free sandbox. Pin dependencies and reviewed models. Prevent embedded execution and network access. Test malformed, oversized, unsupported and instruction-bearing fixtures with resource telemetry. |
| Token theft or network exfiltration | Restrict trusted identity claims, shortest practical token life, scoped read-only access, and process-specific egress. From the parser environment, attempt connections to metadata, arbitrary hosts and approved intake endpoints using synthetic probes. All must fail. |
| Cross-boundary leakage via logs, website or artifacts | Fixed error codes, aggregate telemetry, private backup destinations and a strict publication allowlist. Test synthetic private markers against logs, output, artifacts, snapshots and CI configuration. |
| Misplaced rights or unintentional public attachment | Default hold for unclear consent, sensitive material or unsupported versions; separate reviewed derivatives, publication rights and revocation. Test that a lease revoked mid-job cannot commit or publish. |
| Disk loss, accidental deletion, corruption or partial writes | Transactional SQLite, consistent backups, off-host protection and tested restore. Simulate an interrupted worker, VM failure, corrupted backup and partial Drive inventory. |
| Runaway resource use, cost or abusive uploads | Use input-size, duration, queue-depth, count and disk quotas. Fixed host size, one scheduled worker, no autoscaling/GPU by default. Test disk thresholds and CPU/RAM and timeout enforcement. |

## Operations, backup and disaster recovery

- Set an initial planning objective of **24-hour RPO** and **one business day RTO**, pending owner approval and a measured drill. Keep a daily consistent backup using the SQLite backup API or a quiesced database. Encrypt before uploading to a distinct restricted destination. Validate integrity and version metadata without public filenames or contents. Store opaque object names and a protected restore manifest.
- Propose 7 daily, 4 weekly, and 3 monthly backup tiers after retention and rights review. Use bucket public-access prevention, uniform bucket-level controls, restrictive object roles, region policy, versioning or retention where approved, and owner-approved deletion. Test the cost and loss-recovery implications before retaining multiple media copies. Keep key recovery separate from VM access. Restrict who can read or delete backups and review audit logs.
- Restore to a clean, isolated host using an approved backup and reviewed dependencies. Verify hashes, run SQLite integrity checks, compare aggregate row counts and revision history, and run synthetic lease/reprocessing checks. Confirm current rights and reconcile the next scoped inventory before resuming work. Fence the old host and revoke its access if required before enabling a replacement writer. Preserve the last known-good backup and keep documented recovery credentials and contact flow available to the approved operator.
- Monitor last successful inventory/backup, queue age, stuck leases, retry counts, resource utilization, disk and backup growth, denied network calls, and estimated charges. Alerts use bounded counters and redacted codes. Do not print provider file IDs, private titles, source text, credentials, hashes or derived descriptions. Use approved private alert destinations only.
- Start with resource limits, a single host and fixed size, conservative daily quotas, and no dynamic provisioning. Configure budget alerts and billing anomaly alerts after approval. Cloud budgets are notification tools and do not cap spend. Add disk/egress/backup size limits and pause work on threshold breach. Avoid automatic deletion of authoritative originals, registry or backups in response to a budget event.
- Patch the host and pin reviewed dependency versions through a credential-free build stage. Test schema changes and synthetic processing before upgrades, take a verified pre-upgrade backup, and document rollback. An application-only rollback may require restoring the compatible database and reconciling later events. Keep signed/pinned package provenance and exclude private records from crash dumps, monitoring payloads and build caches.

## Approval gates and deployment checklist

1. [ ] Approve provider, region and residency boundary, monthly cost ceiling, resource inventory and exact quoted prices.
2. [ ] Approve IAM and Drive scope/sharing separately. Verify read-only access using synthetic content or explicitly approved integration data. Confirm WIF mappings and unchanged existing workflow permissions.
3. [ ] Approve admin, encryption, key/recovery, egress, audit, and backup policies. Configure infrastructure and credentials only in a subsequently authorized deployment task.
4. [ ] Verify private store paths, container and UID separation, no parser network/metadata access, restricted logs and alert destinations, resource/cost controls, and non-persistence in CI or site output.
5. [ ] Integrate and exercise completed Phase C contracts using synthetic data. Test revision integrity, lease fencing, malformed inputs, retries, crash recovery, backup integrity and a clean-host restore.
6. [ ] Obtain explicit authority before any live access. Limit scope to a short pilot, disable publishing and optional semantic inference, and review counters and recovery results with Bibek.
7. [ ] Request separate approvals for additional formats, inference models, task scale-up, public releases, or expansion of permissions.

## Integration plan

- **C.1–C.2** provide stable sources, revisions, rights, typed units, transactional persistence, and interrupted-work recovery. Verify the deployed schema and use a consistent backup before migration.
- **C.3** consumes only authorized private evidence. Put relationship and enrichment capabilities behind reviewed migrations and preserve decisions as candidates. Candidate similarity never grants source rights or publication eligibility.
- **C.4** adapters feed bounded, validated document and markup results through the local intake boundary. **C.5–C.6** use isolated image, OCR and media workers with per-job checkpoints, typed regions/timestamps, and synthetic first-batch validation. Verify workload limits before enabling each adapter. C.3–C.6 have been integrated on the consolidated development branch. See the [integration report](PHASE_C_INTEGRATION.md) for verified synthetic handoffs and remaining private deployment gates.
- Retain production V3 and preserve unclassified units. Future semantic and publishing capability require independent approval. Keep the VM pilot operational with the demonstrated local paths while dependency, model, or publication reviews proceed separately.
