# Development blockers and approval gates

- Public release requires authenticated owner action for each exact reviewed revision. Production requires a trusted identity with MFA and revocation, independent rights and evidence resolution, and a protected release destination. A development session, editorial approval, or hosting approval is insufficient.
- Production Drive access requires a separately approved read-only scope and owner-confirmed source permissions. Current Drive behavior is covered by mocks and synthetic fixtures. Existing Workload Identity Federation and V3 remain unchanged.
- Live or scheduled processing requires approved infrastructure, budget, encrypted private storage and recovery, process isolation and monitoring. Production AI inference requires approved models, provenance and licenses, separate evaluation, egress control and resource limits.
- Production deployment, any merge into main, Google Cloud permission changes, external transfers and paid services require separate approval. Pricing, payments, proposals, negotiations and contracts remain with Bibek.
- The local Studio has formatting and rendered preview tools. Production identity, live contacts, reviewed portfolio content, external marketing, and public configuration changes require their own integration and review.
- The configured GitHub client receives HTTP Forbidden on pull request API access. HTTPS Git fetch and push are available. Use the prepared description when opening the review through GitHub.

The synthetic end-to-end rehearsal can continue without infrastructure. Real OAuth verification, Drive access, production inference, scheduling and the public destination remain separately authorized actions. The [acceptance tracker](scripts/PLATFORM_ACCEPTANCE.md) distinguishes these external gates from pending local software.

- Chromium is available locally. Playwright's Firefox and WebKit download endpoints return HTTP 403, so completing cross-engine acceptance requires the reviewed engines on an authorized machine. Manual screen-reader review also remains open.
- The pinned static embedding model has zero classification coverage on its held-out set and linked unrelated templates in the boundary benchmark. Reviewed offline model artifacts and independent evaluation are needed before using model outputs beyond private suggestions. Exact-sentence claim support leaves paraphrase and factual verification open.
