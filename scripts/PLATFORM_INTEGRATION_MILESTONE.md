# Private platform integration milestone

The starting remote checkpoint was `8decf69`. This milestone preserves the existing owner-controlled release boundary and adds local connections across formats, intake, activity, learning paths and a preview release destination.

```mermaid
flowchart LR
    A[Fixed synthetic inventory] --> B[Scope and revision lease]
    B --> C[Document extraction]
    B --> D[OCR observation fixture]
    B --> E[Timed transcript fixture]
    C --> F[(Private SQLite registry)]
    D --> F
    E --> F
    F --> G[Unit-local classification preview]
    F --> H[Retry and hold counts]
    G --> I[Authenticated Studio activity]
    H --> I
    J[Exact reviewed revision and owner action] --> K[Private staged package]
    K --> L[Atomic preview destination pointer]
```

## Implemented behavior

- Document projection now has companion image and transcript projections. OCR lines retain bounded regions and evidence quality. Transcript evidence retains the source revision, audio stream and time range. Transcripts and potentially unsafe or unreliable OCR stay in review. Metadata-only images remain held. The registry retains the acquired-byte digests and authorization checks.
- The standalone visual demo uses a deterministic five-tick workload and temporary files. It exercises an actual plain-text extractor and injected diagram OCR and video transcript observations. The first tick completes nine sources and encounters one temporary failure. The second tick defers it. The third tick completes the recording. A changed source then stays held until the fixture explicitly grants processing rights for the new revision. The cohort covers all eight dimensions and verifies an exact duplicate and a conflicting revision. It reports only aggregate data. The unit-local classifier previews usable evidence and leaves uncertain observations unclassified without altering the production classifier or approving a taxonomy decision.
- The owner-only Activity Logs view reads up to 25 committed article, settings and latest review records without draft text. The synthetic demo also shows aggregate retries and held evidence. Review records represent the current state for a given revision. A complete append-only review audit and scheduled monitoring pipeline remain separate software work.
- Two curated learning sequences resolve against approved category labels and existing articles. Existing articles link to applicable learning paths and related articles in the same category when available. The current public catalog contains one article, so its continuation links point to a real sequence and dimension.
- An explicit private preview option atomically stages the verified article package and advances a SQLite destination pointer under compare-and-swap. Retries are idempotent. A stale pointer, failing package check or revocation rolls back the transaction. The destination is an internal rehearsal and has no route to the public tree.

## Remaining acceptance

Use the [gap analysis](PLATFORM_GAP_ANALYSIS.md) to track open software. In particular, the local observations exercise typed interfaces. They do not supply a verified transcription or vision model. A complete knowledge review workflow still needs versioned taxonomy proposals, reviewed enrichment actions, original generated lessons with evidence verification, and an offline held-out model evaluation. Media derivative management, broader visual editing, an append-only audit, a persistent scheduler and a transactional public publisher are open. The preview pointer does not synchronize an actual public Master Content Index.

Cloud hosting, credentials, real data, live model/provider activation, autonomous schedules and public release remain separate owner decisions. The target environment must pass identity, least-privilege scope, resource isolation, encrypted backup and independently checked restore before any live workload. Every public revision still requires the exact authenticated owner action.

The illustrated project book can reuse this architecture diagram, the actual browser captures of learning paths and Studio activity, and the recorded regression and recovery data.
