# Phase F · Synthetic offline publication validation

## Scope and entry point

`release_validation.gate` is a standalone fail-closed prototype. It reads only typed values supplied by the caller. It does not contact sources, invoke a model, build or upload a website, or modify a registry. No authenticated workflow imports it. Synthetic examples mirror the release boundary without claiming private-data or live publishing readiness.

Use `ReleaseCandidate(candidate_id, title, body, canonical_path, claims, evidence)`. A `Claim(text, evidence_ids)` covers one visible paragraph, with exact normalized equality to at least one reviewed excerpt. `Evidence(evidence_id, excerpt, public_reference, rights_authorized, source_reviewed)` belongs only inside private review. Cover each paragraph in order and provide an independently reviewed source locator for each referenced excerpt. Optional headings use a small vocabulary of editorial labels. Source excerpts are filtered for instruction risks and remain outside public artifacts.

Use `digest_candidate(candidate)` to bind approval to the exact candidate, evidence metadata, and policy version. `validate_release(candidate, approval)` returns only `approved`, `candidate_digest`, and fixed issue codes. A `ReleaseApproval(candidate_digest, reviewer_id, public_release_authorized)` is required. The API assumes approval and source-review facts were recorded by a separate trusted approver. A value of `True` from a generator, source, provider, or request payload conveys no authority. An eventual live release needs independently authenticated approval, a durable decision log, and a final revocation and authorization check. A bare validation report is not approval. The release caller must rerun the gate against the exact output candidate and trusted approval.

## Controls

- Bound input and review-record sizes. Reject missing approvals, stale digests, invalid public routes, duplicate evidence IDs, unrestricted headings, incomplete claim coverage, missing citations, and unreviewed or rights-uncertain evidence.
- Match verbatim evidence after approved canonical normalization. A short claim cannot gain approval from a substring of a longer excerpt that changes its meaning. Exact quotation controls scope. Factual correctness, source authority, attribution, commercial use rights, and the accuracy of every title still require human review.
- Restrict this initial release surface to plain paragraphs and allowlisted editorial headings. Reject raw HTML, active Jekyll expressions, unsafe Markdown constructs, hidden controls, and inline links. Source references are reviewed HTTPS locators kept on the private side. No reference requests are made.
- Check visible text for known sensitive patterns, including private addresses, local names and home paths, credentials, contact-like information, and internal identifiers. Check both candidate text and excerpt text for common instruction-injection phrases. Treat all source and provider text as inert. Reports use fixed issue codes, and candidate and evidence representations hide their content.
- Phase G should emit only explicitly reviewed public title, body, and path from a fresh successful check. Keep evidence, review IDs, digests, and regression fixtures out of public output. Serialize any publication front matter with a safe encoder and keep review identity separate from rendering and publishing identity.

The scanner is deliberately conservative and incomplete. Contextual personal identifying information, project names, paraphrased instructions, images, rendered links, confidential graphs, and reconstructable layouts need additional assessment before approval. This gate supports deliberately narrow text rehearsals. Rich content, original photos, derived visuals, third-party media, source fetch and hash verification, link reachability, accessibility, SEO, and real release authorization remain separate approval gates. Never interpret a successful prototype report as permission to publish.

## Tests

Run the focused regression with the existing standard-library test runner.

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scripts python -m unittest discover -s scripts/tests -p test_release_validation.py
```

Synthetic cases cover exact-version approval, approved paragraph and inert heading structure, missing proof, incomplete or partial quotes, rights and references, network and contact disclosure patterns, unsafe rendering inputs, prompt injection in both output and evidence, malformed records and protected representations. No private source or production identity was accessed.
