# Phase I — Local synthetic draft handoff

`private_draft_handoff.handoff_private_draft(registry, editor_database, request, provider=None)` stages a single synthetic draft between the Phase C registry, Phase D plan, Phase E draft assembler, and H.2 editorial SQLite store. The caller supplies a reviewed plan, explicit drafting approval, and an evidence kind and section role for every reviewed unit. The caller also initializes the synthetic editor and passes its existing database path. This module has no entry point, network client, Google Drive access, model loader, endpoint, publishing path, or workflow hook.

## Authorization and staging

The handoff accepts only an explicitly synthetic registry scope and synthetic source provider. These are development boundaries for trusted callers. It resolves each planned unit at its exact current, available, completed revision. Processing permission, ownership, sensitivity, unit quality, source, and locator must still match the reviewed plan. Publication authorization cannot restore processing permission. A formerly current revision is held even if it remains readable through the preservation registry.

After Phase E selects excerpts, the handoff rereads the evidence and compares it with the original snapshot, including the revision's latest audit event. This catches intervening rights changes even when the original permission was restored before the final check. A registry writer lock then fences out concurrent changes until local editor staging finishes. The fixed lock order is registry before editor. The renderer keeps claims visibly quoted and retains their evidence kinds. Source IDs and typed locators remain in an adjacent private provenance record.

A successful handoff adds a new H.2 draft at revision one, its original revision record, and a private provenance record in one transaction. The draft has status `draft`. The handoff neither submits it to review nor creates an approval record. A revision or series-extension plan records its target only as private provenance and leaves all existing articles and editor revisions intact. The prototype stages text only.

## Idempotency and recovery

A stable plan ID maps to one handoff in the target editor database. A deterministic digest binds the plan action, target, title, draft kind, evidence, and the explicit section and evidence designations. An identical retry first verifies current authorization and returns the original draft ID and imported revision without rerunning the provider or altering human edits. A changed request under the same plan ID is held. Concurrent retries serialize and converge on one draft. If any target insert fails, the entire editor transaction rolls back.

The result is a fixed status and, for successful stages or replays, an editor draft ID and imported revision. Private excerpts, identifiers, hashes, and source locators stay out of result representations. Editor files must be regular owner-only SQLite databases in owner-only directories outside Git checkouts. The new `private_draft_handoffs` table keeps private data inside the local editor store. Existing H.2 tables and code are unchanged. This prototype pins the current Phase C SQLite adapter and H.2 storage schema. Production use needs reviewed public adapters, isolation, verified identities, a policy for revoking access to material already staged, and separate approval.

## Verification

Tests use a temporary synthetic registry and H.2's actual storage functions. They cover typed citations, review isolation, concurrent and ordinary replay, human edit preservation, source revision and rights changes, invalid evidence, synthetic scope, rollback, target metadata, and private paths.

```bash
PYTHONPATH=scripts python3 -m unittest discover -s scripts/tests -p 'test_private_draft_handoff.py' -v
```
