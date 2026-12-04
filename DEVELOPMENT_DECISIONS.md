# Development decisions

- Keep source acquisition, classification, editorial planning, draft generation, release validation and publication in separate trust boundaries.
- Keep V3 and the authenticated workflows unchanged. Semantic and multimodal providers remain replaceable, with synthetic fixtures for development.
- Build G as an offline release rehearsal gated by F. Treat content, authorizations, reviewer identity and site destinations as distinct inputs.
- Keep public branding and navigation stable while H is evaluated on a separate preview branch.
- Store development checkpoints outside the public Jekyll output.
- Keep private inference allowances in one explicitly initialized local SQLite ledger per approved policy. Reserve the maximum before dispatch, retain ambiguous or failed usage, and block if the ledger is unavailable.
- Derive the staged content index from validated packages and omit private audit and source details. Keep production destination synchronization behind the owner-only publication gate.
