# Phase I — Offline private operations foundation

## Scope

The Phase I trial is a manually invoked tick over synthetic fixtures. It provides a testable scheduling, queue, lease, retry, recovery, and reporting boundary for an eventual private worker. It leaves the live workflow, classifier, site and schema as they were on the Phase C integration base. It installs no scheduler, provider client, credential, telemetry service, infrastructure, or publishing path.

`SyntheticOperationsRegistry` uses the existing SQLite registry with the fixed scope `synthetic-phase-i`. Use an owner-only temporary directory outside all checkouts and pass only synthetic data. `run_synthetic_tick` accepts a timestamped bounded inventory and an explicit extractor callback. The runner rejects provider identifiers other than `synthetic-phase-i`. The scope check is a fixture safeguard. Callers remain responsible for using only trusted local synthetic callbacks and inputs.

## Tick and recovery

1. Validate scope, provider labels, inventory age, and observation limit. Acquire a nonblocking owner-only companion-file lock on the local filesystem. A competing invocation receives a `busy` report. Keep the lock file in place to retain a consistent lock identity.
2. Compare the requested inventory time with the last inventory timestamp stored in SQLite. An early tick returns `not_due`. An accepted tick applies the existing durable reconciliation. Partial inventories do not imply removal. Fresh observations of a new revision do not grant processing rights.
3. Prioritize existing eligible work and apply the per-tick claim ceiling. Check current revision, availability, MIME support, and explicit processing rights. Use the existing SQLite lease claim and exact-deduplication decision. Already completed revisions avoid extraction. Newly discovered held items require a separate rights decision before any work.
4. Execute the synthetic extraction callback within the caller. Limit the number of returned units and their UTF-8 text bytes before persistence. Complete only through the registry so that revision, rights, and lease expiry are checked again. Typed provenance and unclassified evidence use the existing private storage path.
5. Retry only simulated transient reads and interrupted work. Read failures back off exponentially from the first delay, capped by policy. Use the append-only `claimed` events for a per-revision attempt budget. A malformed output or unexpected callback error is held for review. An interruption leaves the lease active until expiry. A future eligible tick can recover it without allowing the old lease to complete. Reopening the database retains cadence, attempt budget, and retry state.

Defaults are a 60-second cadence, 120-second maximum snapshot age, five-minute lease, three claims per revision, 60-second initial retry delay capped at 15 minutes, 500 observations, 20 claim attempts per tick, and at most 1,000 units and 1 MB of UTF-8 text per job. The policy is test-configurable within fixed ceilings. An invocation performs one tick and never loops, sleeps, or reaches an upstream service. Limits cover accepted work and results. They do not enforce a CPU, memory or wall-time limit on an arbitrary callback before it returns.

## Operational reports

The JSON report contains an allowlisted run status and nonnegative aggregate counters for observation, work, fence, hold, duplicate, retry, and failure outcomes. It includes no filenames, provider IDs, private locators, extracted values, timestamps, tokens, exception text, or traceback. The runner does not write to stdout or stderr. Adapters need their own log and process hygiene. The Phase I report is an offline interface for future monitoring rather than a configured alert channel.

The filesystem lock serializes ticks on one trusted host. Direct registry users are outside that lock. The existing transactional lease and authorization checks still fence their stale completions. Attempt accounting assumes one operations runner per registry and a consistent test clock. This design does not support multi-host workers, live provider revalidation, persistent queue transport, or a production failover policy.

## Validation and rollout

Synthetic tests exercise persisted cadence and backoff, exhausted retries, an interrupted callback and expired lease recovery, competing tick rejection, stale revision and revocation fencing, partial inventory, exact duplicates, aggregate leakage checks, and a real local plain-text extraction through the C.4 document projection. SQLite schema and authenticated workflow behavior remain independent.

Before any live integration, obtain separate approval for an encrypted private host and backup restore drill, dedicated least-privilege identities, current upstream revision checks before reading, bounded isolated worker processes, authorized aggregate alert destinations, and spending controls. Test restore and reprocessing on approved synthetic material before private intake. Require separate approved release controls for publishing. [Phase C.7 design](PHASE_C7.md) · [Phase C integration boundaries](PHASE_C_INTEGRATION.md)
