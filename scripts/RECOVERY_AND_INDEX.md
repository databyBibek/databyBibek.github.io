# Encrypted platform recovery and private Master Content Index

## Recovery exercise

Run `PYTHONPATH=scripts python -m private_pilot.platform_recovery` with the pinned Phase C dependencies and local GnuPG. The exercise creates only disposable synthetic inputs in an owner-only temporary directory. It snapshots three quiesced SQLite databases, validates a versioned manifest and every file hash, encrypts the group, rejects altered ciphertext, and restores into isolated storage. The fixture passphrase is public and cannot protect real data.

The registry snapshot contains source revisions, pending tasks and lease/audit history. The Studio snapshot contains draft history, editorial events, settings, a checksum-verified raster and descriptor, the release journal and the preview index history. The budget snapshot contains the conservative reservation ledger. The drill checks a synthetic draft-to-source link across stores. It advances the original fixture after taking the snapshot to simulate a source grant and editorial approval revocation and additional usage.

Archived permissions are treated as historical. The exercise clears restored grants and approval rows, preserves review and release history, and removes the preview pointers from the restored copy. It intentionally regrants processing for one independently approved fixture and confirms that the expired task commits exactly once. A revoked fixture remains held. An attempted release with the old approval is denied. The budget is reconciled against the separately retained post-backup usage floor before reuse. Without a trustworthy floor, inference stays disabled.

Interruption before a coherent archive is produced leaves no usable restore target. Cross-store policy changes run only inside isolated disposable staging. A real deployment still needs externally trusted revocation and usage data, an authenticated archive and verified key custody, writer quiescence, post-restore checks and an explicit activation step.

## Local index rehearsal

The authenticated Studio **Published Articles** section accepts a separate owner confirmation to synchronize or archive the predefined synthetic entry. The backend validates exact staged release and editorial review, a validated taxonomy dimension, category, tag and series set, confidentiality-checked SEO fields, an exact metadata digest and an expected index generation.

The history stores a stable draft-backed article ID, canonical route and release revision. A newer private preview pointer holds an older index until an authorized synchronization updates it. Archival removes the entry from the discovery fixture while preserving history. Rollback creates a fresh verified release at the stable route. The export rehearsal writes one bounded-use discovery manifest to a disposable directory using atomic replacement. A fault before replacement preserves the prior file. The JSON is a synthetic discovery fixture. It does not publish HTML or call Google Sheets. A production destination and public tree update still require implementation and approval.

## Reviewed educational visuals

The fixed concept renderer produces PNG motifs from the existing reviewed draft scaffold. It carries fixed labels and no private source text or image metadata. The synthetic Studio Media catalog shows the stored raster with alternative text and a caption. The private raster endpoint checks owner authentication and the content checksum. A concept remains review material and can never attest to genuine professional work or authorize publication.

## Next verified checkpoint

Resume from the branch tip and consult [platform acceptance](PLATFORM_ACCEPTANCE.md). Run `PYTHONPATH=scripts python -m semantic_benchmark --baseline-only --workload` to reproduce deterministic evaluation without acquiring model artifacts. Add an independently verified and licensed transcription runtime and compare it against timestamped reference fixtures before moving beyond injected observations. Keep native media execution bounded and all production paths disabled.
