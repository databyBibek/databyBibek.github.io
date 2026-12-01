# Editorial Studio hosting readiness

The Studio stays inside the private processing boundary and outside the Jekyll build. Its loopback server and synthetic sessions are for development. Use the Phase C.7 sizing and cost assumptions for planning. Recheck current pricing and the applicable data policy before choosing a host.

| Boundary | Initial production shape | Required exercise |
| --- | --- | --- |
| Owner access | Single allowed owner identity through a reviewed HTTPS access proxy with MFA. Trust the proxy only through a private listener with origin and secure session enforcement. | Prove revoked sessions, untrusted proxy headers and unauthorized origins cannot read or mutate data. |
| Private state | Encrypted single-writer storage for the registry and editorial databases. Separate state, temporary files and read-only originals. Restrict process identities and restore into an isolated environment. | Recover both databases from an encrypted backup and validate revision continuity, retention and least privilege. |
| Drive acquisition | Separate read-only worker with explicit source scope, revision and rights rechecks. Preserve existing Workload Identity Federation where applicable. Restrict worker egress. | Verify out-of-scope access fails, source files remain read-only, and logs contain status counters only. |
| Private drafting | Run approved models under resource caps with no network access. Record revision-bound evidence and uncertainty. Keep drafts, metadata and embeddings in private storage. | Rehearse revocation, duplicate tasks, interruptions, empty extraction, grounding failures and safe restart. |
| Public release | A separately scoped publisher accepts only a verified owner action bound to the exact candidate, destination and current public revision. The worker never gets this capability. | Recheck current rights and approval, verify compare-and-swap and rollback, enforce retries without a second release, and review the public derivative for leakage. |

The current rehearsal stores only approved public fields in a private SQLite ledger. Its injected owner verifier and candidate resolver are test boundaries. Connect an externally verified identity, authorization-controlled candidate and evidence resolution, and a transactionally protected publisher before exposing any production release endpoint. The production owner action must be initiated from an authenticated session and be enforceable independently of editorial status or AI output.

Provisioning, access and identity changes, private Drive access, production model activation and deployment require owner approval. A change to production hosting grants no publication authority. The owner still initiates each release.
