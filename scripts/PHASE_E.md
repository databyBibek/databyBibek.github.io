# Phase E — Grounded private drafts and conceptual visual scaffolds

## Scope and ownership

This is a synthetic-only implementation. It neither opens source providers nor loads the optional B.3 model. No external calls, generated images, Markdown exporters, publishing hooks, workflow changes, or public assets are included. Phase E keeps its models and policy in `grounded_drafts`. It imports approved Phase C value types for evidence locations and rights and uses no registry writes.

The integration point is `grounded_drafts.engine.draft_article(request, provider=None)`. The future Phase D adapter maps an expressly reviewed plan to a `DraftRequest`. The request carries the editor's title, draft kind, resolved evidence, mandatory evidence references, and an optional visual intent. The title stays separate from grounded body claims. Later review must validate titles and any other public metadata independently.

## Evidence and assembly

- Each `EvidenceItem` supplies a private `EvidenceRef` with source ID, revision, unit key, and a validated Phase C locator. Its excerpt remains exact. Its evidence kind distinguishes references, learning, research, proposed work, experiments, and documented experience. An editorial role places the evidence into context, procedure, observations, or limitations.
- Assemble only evidence explicitly marked as synthetic, usable, and approved for drafting with an explicit processing right. Any denied, restricted, uncertain, conflicting, ambiguous-identity, or out-of-scope item holds the entire plan. The prototype trusts the supplied fixture label. A future registry adapter must confirm the actual revision, rights decision, classification of evidence, and provenance before constructing inputs.
- The replaceable `DraftProvider` receives bounded reviewed excerpts and ephemeral integer keys. It never gets raw source locators, source IDs, revision IDs, title, or plan identity. It returns a tuple of section roles and key selections. The engine rejects unknown, repeated, misplaced, or oversized selections and omitted mandatory evidence. Provider failures become fixed hold reasons. The built-in deterministic provider performs no inference. A future provider would require separate approval and a credential-free, egress-denied worker. This library cannot enforce the behavior of an arbitrary injected callable.
- The engine assembles exact excerpts with their source references. It accepts no provider prose, cross-source assertions, or ungrounded statistics. Tutorials require procedure evidence. A professional case study requires a selected observation marked as documented experience. Proposed work can accompany documented experience without losing its distinct evidence-kind label. This prototype validates reviewed input metadata. It does not establish that a source statement is true or discover contradictions in free-form evidence.

Output is a private `DraftResult`. A hold contains a fixed reason and no partial draft. Successful `GroundedDraft` objects carry the immutable `private_review` status and a mandatory independent-review marker. Drafts and individual claims omit private content and references from routine object representations. The caller must still treat the entire object and any serialized representation as private. Keep source information and draft text out of public logs and artifacts.

## Visual intent and downstream gates

A visual requires separate retention, processing, and concept-preparation authorization plus selected evidence provenance. The supported themes are abstract workflow, generic equipment, and fictional network. Each uses fixed fictional descriptions, captions, and alternative text. No excerpt, source identity, topology, coordinate, or original pixel is inserted into those strings. The concept contains private provenance and an immutable conceptual label. It requires independent review and never provides evidence that work was performed. The module produces no image file.

Phase F receives structured draft evidence, the original reviewed plan, and a separate trusted evidence resolver. It must recheck source availability, permissions, fidelity, sensitivity, accessibility, visual disclosure and reconstruction risks, and any editorial additions. Processing and drafting rights convey no publication approval. A later release boundary may accept only separately approved, sanitized public derivatives. Do not wire this prototype into authenticated processing or Jekyll.

## Reproduction and limits

Run the integrated synthetic suite using the optional Phase C environment. The isolated Phase E tests use only the base project dependencies.

```bash
PYTHONPATH=scripts python3 -m unittest discover -s scripts/tests -p 'test_grounded_drafts.py' -v
```

The first pass covers articles, tutorials, case-study brakes, exact excerpt and locator retention, required evidence, denied or uncertain inputs, malicious provider outputs, controlled visual ideas, and no private values in routine results. This is a structured draft foundation. Generated prose, live source adapters, confidence calibration, image generation, and release approval remain separate work.
