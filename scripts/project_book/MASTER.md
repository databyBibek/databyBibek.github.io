---
title: "From an Idea to an Intelligent Knowledge Platform"
subtitle: "Design, Development and Implementation of an AI-Powered Autonomous Knowledge Management and Publishing System"
author: "Bibek Ghimire · Octal Network"
date: "Development edition · 2 December 2026"
---

# Reading this edition

Data by Bibek connects technology, knowledge and experience. Its aim is to preserve and organize technical work over a lifetime, prepare educational material privately, and share only explicitly approved derivatives. This edition records verified local development and pending acceptance. It does not certify production readiness.

## Contents

1. Vision, requirements and authorship
2. Architecture and storage
3. Intake through owner-controlled release
4. Security and failure recovery
5. Installation and operating manual
6. Testing, observed results and limitations
7. Development history and commissioning decisions
8. Glossary and references

# Vision, requirements and authorship

The Octal Network organizes knowledge through eight fixed dimensions. The catalog can grow through controlled categories, subcategories and learning series. Google Drive remains authoritative for original material. SQLite preserves private revisions, provenance, processing state and review decisions. The public Jekyll site consumes explicit approved derivatives. The owner gives each exact publication authorization independently of extraction, classification and drafting.

Bibek Ghimire defines the project purpose, permanent architecture, private boundaries and publication decisions. AI-assisted engineering translates those requirements into reviewed code, tests and technical documentation. A synthetic case study illustrates behavior only. It confers no real project credit, employment history or professional evidence.

# Architecture and storage

![Figure 1. Local architecture showing the private workflow and the owner release boundary.](figures/architecture.png){width=95%}

| Component | Responsibility | Why this choice |
| --- | --- | --- |
| Jekyll | Public pages, routes, search metadata, feeds and sitemap | Static builds keep the public boundary simple and preserve existing links. |
| Studio and local owner sessions | Private editing, source and relationship review, release rehearsal and activity | A loopback application provides runnable acceptance while production identity and HTTPS remain gated. |
| Private SQLite registry | Typed evidence, source rights, revisions, leases and relationships | Transactions bind updates to exact revisions and support an inexpensive single-writer deployment. |
| Editorial SQLite | Draft and settings revisions, media, approvals, audit and index history | Separating this store supports distinct access and restoration policies. A coordinated backup quiesces writers. |
| Budget SQLite | Conservative inference usage reservations | Reserving before dispatch prevents repeated work from silently resetting allowance. |
| Provider contracts | Drive transport, transcription, visual and semantic models, lesson proposal and verification | Synthetic and local implementations exercise boundaries without production credentials or network inference. |

The developer checkout contains the Jekyll templates, Octal taxonomy and excluded private tools. Start with `PROJECT_VISION.md`, `AGENTS.md` and the consolidated `scripts/PLATFORM_ACCEPTANCE.md`. The `private_library`, `private_operations`, `grounded_drafts`, `editorial_dashboard` and `private_pilot` packages own separate boundaries. Existing authenticated workflow identities remain separate from the Studio.

# Intake through owner-controlled release

1. Observe a source identity and revision under a bounded read-only scope. A fresh revision carries no inherited processing permission.
2. Claim a source revision and persist typed evidence. PDF pages, image regions and media timestamps carry different provenance types. Unsupported inputs remain held.
3. Compare exact fingerprints and propose reversible relationships. A possible conflict remains a review decision. Preserve unclassified knowledge.
4. Plan against reviewed evidence and the publication index. Provider output is a private proposal. Support and verify each claim against explicit citations.
5. Edit the draft in the Studio. Every saved content change creates a new revision. Compare saved versions before restoring text into a new draft.
6. Submit and approve a specific revision. Then perform a separate authenticated owner action to stage a private release. The rehearsal accepts validated metadata for its private discovery index.

![Figure 2. Studio comparison shows the earlier and current saved drafts with focus on the comparison region.](screens/revision-compare-desktop.png){width=96%}

![Figure 3. The owner-confirmed private Master Content Index rehearsal.](screens/private-index-desktop.png){width=96%}

![Figure 4. End-to-end private processing and owner release sequence.](figures/lifecycle.png){width=100%}

# Security and failure recovery

| Failure | Tested response |
| --- | --- |
| Source revision or rights changed during processing | The registry fences the lease and refuses to commit. |
| Process dies after committing extraction | A recovered task observes the committed revision and acknowledges it without extracting again. |
| Approval becomes stale | The exact-current-revision check stops release. |
| Metadata and preview pointer drift | The private index refuses discovery export until an authorized update reconciles them. |
| Backup is corrupted or interrupted | The fixture rejects altered ciphertext and cleans the isolated target. |
| Backup predates a revocation | The restore clears active grants, approvals and preview pointers. It preserves historical audit evidence. |
| An old budget snapshot omits consumed use | The drill reconciles usage against a separately held floor before enabling any fixture inference. |

![Figure 5. Recovery quarantine and private index reconciliation.](figures/recovery.png){width=100%}

The rehearsal key is public fixture material. It cannot secure private originals. Production requires independent revocation data, real key custody, HTTPS, role separation, runtime isolation, and approved activation. The current review does not establish a comprehensive security audit. No local callback may publish or produce unreviewed external side effects.

# Installation and operating manual

Follow `scripts/LOCAL_VISUAL_REVIEW.md` from an Intel MacBook checkout. Install the documented Ruby 3.4, Bundler 4.1.1 and Python 3.12 dependencies. Start Jekyll at `http://127.0.0.1:4000/` and the synthetic Studio at `http://127.0.0.1:8767/`. The Studio prints a temporary owner secret for its disposable SQLite workspace.

Browse the public Knowledge Library and select an Octal dimension. In the Studio, open Source Library and verify the synthetic taxonomy proposal, then inspect the lesson and its source revision. Review the generated routing draft, compare saved revisions and apply a revision-specific review. A separate confirmation stages the synthetic release. The Published Articles panel shows its private index rehearsal and archive operation. The media panel displays a checksum-verified conceptual illustration. These controls act inside the loopback synthetic workspace.

Administrators can run encrypted recovery with `PYTHONPATH=scripts python -m private_pilot.platform_recovery`. For queue recovery, see `scripts/OFFLINE_SCHEDULER.md`. Preserve an isolated restore target, verify the package and external policy floors, and keep all active workers disconnected until recovery acceptance. Production timing and retention are presently design estimates.

### Troubleshooting

- If private functionality is unavailable, confirm the correct local Studio port and use the current temporary owner secret. Refresh expired sessions.
- If a draft or revision is stale, reload the current revision and compare. Preserve pending edits before replacing text.
- If the index reports drift, verify the exact release, current approval and index generation before retrying. Keep invalid packages held.
- If transcription or semantic processing is unavailable, preserve the evidence and report an explicit hold. Avoid substituting model scores from injected observations.

# Testing, observed results and limitations

The integrated fixture exercises twelve sources across the eight dimensions, covering multiple text formats, a duplicate, a restricted item, revised evidence, and an interrupted job. Native Tesseract OCR extracts synthetic diagram labels with typed regions. Native FFmpeg and OCR regressions run separately. The transcript in the integrated fixture is injected, and the reviewed lesson verifier uses expected fixture claims.

The deterministic V3 baseline abstained on all 24 held-out examples and recalled zero of 18 eligible labels. Its eight continuity examples were all correct. Precision on the held-out set is undefined because nothing was assigned. This evidence identifies a semantic coverage gap and places a limit on any readiness claim.

Chromium acceptance runs at 1440×1024, 820×1180 and 390×844. The review includes owner-only controls, comparison focus, dimension filtering, and public build exclusion. It does not replace an independent WCAG audit. Earlier five-run measurements of the local mixed fixture had a 119.6 ms median. The measurements exclude browser activity and native model inference.

![Figure 6. Mobile Knowledge Library.](screens/knowledge-library-mobile.png){width=38%}

# Development history and commissioning decisions

| Checkpoint | Evolution |
| --- | --- |
| `c88fff8` | Phase C private library and multimodal foundations integrated into main. |
| `b9e8639` | Editorial handoff, review, release rehearsal and operational prototypes consolidated. |
| `7e07cf0` | Initial synthetic commissioning, encrypted recovery and budget protection verified. |
| `8decf69` | Octal visual milestone, responsive website and private Studio demo. |
| `a8151a7` | Mixed-format fixture and reviewed relationship workflow. |
| `1762537` | Durable queue, editorial audit and private preview recovery. |
| `0c947d0` | Three-store restore, owner-controlled preview index, conceptual images. |
| `1e36cd6` | Source-bound taxonomy review, grounded lesson prototype and OCR provenance. |
| This edition | Dimension filtering and private revision comparison, refreshed browser evidence and consolidated book draft. |

Work remains on native speech recognition, reviewed semantic models, chart and diagram evidence, broad editor round-trip support, public inquiry management and production publication synchronization. Hosting is deferred. Owner acceptance precedes any commissioning. A compatible benchmarked host, reviewed TLS and identity, a private backup plan and explicit authorization for Google Drive, model activation, scheduling and the production release destination are separate decisions.

# Glossary and references

**Revision fence** means that a worker or approval is bound to an exact version. **Abstention** preserves evidence when the classifier cannot safely assign a category. **Usage floor** is independently established consumed budget used to prevent stale restoration from reopening spent allowance. **Private preview** is an isolated rehearsal destination. **Master Content Index** is the catalog that ties stable articles and discovery metadata to their verified release state.

Repository references include `PROJECT_VISION.md`, `DEVELOPMENT_STATUS.md`, `DEVELOPMENT_BLOCKERS.md`, `scripts/PLATFORM_ACCEPTANCE.md`, `scripts/RECOVERY_AND_INDEX.md`, `scripts/INTELLIGENT_EDITORIAL.md` and `scripts/PRIVATE_SYNTHETIC_PILOT.md`. Historical test counts and commit identifiers follow the repository tracker. This development edition will grow as evidence becomes available.

# From a personal knowledge archive to an extensible platform

The starting question was practical. Technical notes, photographs, troubleshooting details and project records accumulate over years, while useful context can disappear from the places where it was first recorded. Data by Bibek started as a public portfolio and technical website. A major change in direction separated the private record of how a task was performed from the educational material that an owner is willing to share. The stable website remained the public output of that process.

Early development encoded the eight dimensions and introduced deterministic classification. The initial static taxonomy solved navigation and identity. It did not solve ambiguous inputs. A persistent private registry was introduced to preserve uncertain material, explicit source rights and exact source revisions. This made abstention a safe outcome. Bounded extraction and duplicate checks were then added before article drafting so indexing errors and duplicate imports would not multiply downstream.

Later phases moved from scripts to coordinated workflows. The Studio made it possible to stage, revise, compare, and explicitly review content without giving the draft any publication authority. The queue introduced leases and retry budgets. A real interruption exposed a distinction between a job committing its private evidence and a queue receipt acknowledging that commitment. Recovery now inspects the durable revision state before choosing whether to process again. Release rehearsal uses independently authenticated confirmation after review, and retains a private audit trail and stable canonical URL.

The timing of owner-controlled publication matters. A prior design discussion considered unattended publication after an approval gate. The permanent rule now requires an authenticated owner to initiate every exact public release, even after a draft has passed all checks. This avoids allowing software, a timer or a restored approval to substitute for that decision.

# Local offline model and professional workflow evidence

Native PocketSphinx recognition was added as an optional module. A pinned Linux wheel executed in its own bounded worker. On one synthetic sentence it recognized all nine words. Across three synthetic sentences, the word-edit rate was six over 24. These results show functional word timing and meaningful limitations in technical terms. The local contract keeps all recognized words and time ranges provisional. Native performance on private speech remains unknown.

A previously reviewed static embedding package also ran locally. The held-out classification test remained at zero coverage, while a separate 11-pair related-knowledge evaluation detected three of eight related pairs without proposing a relation for the unrelated fixtures. The model can provide narrow hypotheses for owner review. Its evaluation does not support automatic classification or semantic deduplication.

The public portfolio remains an educational record and a channel for future collaboration. The private Studio now rehearses reviewing and archiving a synthetic inquiry through revision-fenced state changes. This gives the owner a place to inspect a conceptual engagement workflow while public receipt, outbound contact, consent and retention policies remain separately reviewable.

![Figure 7. Private Studio inquiry review showing an archived synthetic record.](screens/studio-inquiries-desktop.png){width=95%}

The engineering appendices that follow preserve historical decisions. A phase document may describe its own earlier milestone or a then-open issue. The current acceptance tracker takes precedence for overall status.


# From private index to an isolated website

The first private discovery rehearsal verified that an index could be serialized and replaced atomically. It left a separate question. Could the archive reinstate a published route or the current index drift while pages were rendering? The disposable Jekyll rehearsal resolves an exact index and its staged body together, builds a noindex website and rejects a changed index after building. The tested archive removed the synthetic route from both the manifest and output. The public artifact and production repository stayed unchanged.

Two initial accessibility findings illustrated the value of checking actual browser state. The current dimension marker failed text contrast on its rendered background. A technical article table could scroll horizontally but had no keyboard focus target. The site now darkens the marker and wraps the table in a labeled region that joins the tab order when it actually scrolls. These are targeted fixes. Automated results cannot stand in for manual assistive-technology testing.

# Visual references, accessibility and sandbox integrity

An editing tool should preserve an author's Markdown when switching modes. The Studio tests the supported link and private raster representations by opening them visually, reading the Markdown back and comparing the exact source. An internal sample guide appears as inert text in the editor. The cabinet illustration is loaded from an owner-only route and uses meaningful alternative text. A second browser context without a session received HTTP 401 for that asset. The browser exercise covered desktop, tablet and mobile.

![Figure 8. Visual editing of an inert sample link and authenticated private illustration in the desktop Studio.](screens/studio-visual-references-desktop.png){width=95%}

The publication rehearsal went beyond checking whether the canonical path existed. Fault injection added unexpected rendered text, damaged the manifest, and changed a release's archive state during a build. These faults were detected before a sandbox result could be accepted. A repeat build reads the approved SQLite index again and reconstructs the disposable output. The process has no public destination.

Broader browser scanning detected low contrast in the Categories description and a Privacy link distinguishable from surrounding text only by color. Targeted style changes repaired both. The expanded scan then ran 33 combinations of page state and viewport width without an automated violation, and the keyboard skip link focused the main landmark. The Playwright download service returned HTTP 403 for Firefox and WebKit in this environment. The tests accept those engines when installed locally.

A semantic matcher can assign a high score to unrelated notes that use the same template. A six-pair boundary benchmark surfaced three false links before a written-quantity guard and two afterward. The original pair holdout had made the system look stronger, with three accepted links and no false links. Both results matter. The current offline verifier also limits itself to source entailment at the exact sentence level, where it can refuse changes to measurements or negation. It leaves independent truth and paraphrase review to the owner.

# Preparing for owner acceptance

Checking a rendered article by canonical URL and text left an untested case. A build could emit the correct pages and also an extra file. The private rehearsal now inventories output before it consumes the index or pages. An injected extra page caused rejection. A new run reconstructed the same approved release from SQLite. The publish decision still belongs to the authenticated owner for each exact revision.

The offline model assessment separates ranking from decision coverage. The static model returned the expected category among the first five suggestions for four of 18 labeled examples and the expected dimension for 14. It still made no automatic assignment on the 24-unit holdout. A near-verbatim citation check now also distinguishes ambiguous abbreviation boundaries and holds changed quantities or negation. These tests describe what the software can establish from the cited text. They leave independent fact checking and broader evidence review open.

The speech benchmark moved from an informal generated sentence to a reproducible multi-voice run with a seeded noise case. It incurred ten edits over 49 words. Seven errors came from a single recovery phrase, showing how a pooled result can hide a poor outcome for one voice and topic. The owner acceptance appendix consolidates the Intel MacBook walkthrough for keyboard, VoiceOver, cross-engine behavior, source rights and protected release.

# A futuristic public knowledge library

The owner selected an editorial technology aesthetic for the public experience. The shared Jekyll shell now uses a deep space palette and an optional persistent light reading mode. The hero embeds eight keyboard-operable nodes around the original Octal Network mark. Each uses the existing dimension ID and link, so the visual entry point and taxonomy agree. The website's theme preference stays separate from analytics consent.

![Public homepage with the interactive Octal Network.](screens/futuristic-home.png){width=95%}

The redesign uses public records already available in Jekyll. A published post updates the homepage and search, related views and article archive, plus the existing feed and sitemap. A reviewed subcategory can render a series from public article identifiers. A disposable fixture verified the presentation without mixing synthetic content with the actual build. GitHub Pages uses Jekyll 3.10, whose include parser required assigning the category metadata to a variable before passing it to an include.

The reading layout adds a generated outline, reading time and copy controls for code. Both cover and plain article layouts use the same route and template. The Intel MacBook walkthrough documents the owner's rbenv Ruby, the frozen lockfile and the separate private Studio on loopback.
