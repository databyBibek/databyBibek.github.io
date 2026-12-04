# Synthetic inference broker

`inference_broker.py` provides an opt-in fixture harness for evaluating replaceable provider adapters. Construct an `InferenceBroker` with explicit `InferenceLimits` and an allowlist of provider identifiers paired with exact model identifiers. Each injected adapter receives a `SyntheticRequest` and returns a `ProviderOutput`. The caller must originate requests from synthetic fixtures. The type identifies the contract and cannot establish the origin of arbitrary text.

The broker reserves request count, maximum UTF-8 output bytes and synthetic cost units atomically before invoking the adapter. Input length and maximum requested output are bounded per call. Capacity is retained after failures and invalid responses so retrying does not evade the limits. Cost units are configured by the caller for simulation. The broker returns fixed outcome codes and aggregate reservations. It does not log data or forward adapter exceptions. Results and requests should remain within the fixture harness.

The standard-library implementation includes no model loading, service clients, authenticated workflow integration or automatic retry. Budget accounting is local to one process and broker instance. The byte limit verifies an adapter response after delivery. A Python protocol cannot stop arbitrary code, cap its peak allocation or enforce network isolation.

Before processing real source material, require independently verified rights for the exact revision, approved model licenses and pinned assets, an egress-denied worker separated from source acquisition, hard process time and memory limits, and protected operation-scoped storage. Any future metered service needs separately approved billing and a persistent reservation ledger across workers and restarts. Keep V3 and authenticated workflows unchanged until the applicable reviews are complete.

## Durable synthetic budget

Create an owner-only directory outside any checkout and explicitly initialize `SQLiteBudget(path)` with the approved `InferenceLimits`. Inject the initialized ledger as `budget` when constructing the synthetic broker. All processes using that allowance must share one local SQLite file. Reservations become durable before dispatch and retain the maximum output and configured synthetic cost even on an error or interruption. A missing, unreadable, corrupt or policy-incompatible ledger blocks dispatch. The ledger persists counters and limits alone. The in-memory version remains available for isolated fixtures.

A production budget must be reconciled after restoring from backup so an older ledger cannot reissue spent allowance. Production also requires independently enforced model isolation, reviewed price and output bounds, a documented budget period and reset authority, and approved providers. The present SQLite store contains no provider usage receipts or billing integration.
