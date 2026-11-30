# Phase H.1 — Professional identity, knowledge marketing, and revenue design

**Status:** Design for review. Based on main at `808e01d`. The current Jekyll site has Home, Blog, Categories, About, Privacy, eight dimension pages, and Octal Network navigation. This phase proposes extensions to that structure.

## Objectives and editorial principles

Give readers a clear path from a useful article to relevant work, resources, or an inquiry. Help employers, clients, researchers, and learners evaluate expertise through attributable evidence. Preserve the Octal Network, D01–D08, stable taxonomy IDs, visual identity, and published URLs. Keep educational pages readable and avoid intrusive promotional placements.

Build public claims from reviewed evidence. Distinguish completed professional work, personal projects, research, learning, proposed work, and conceptual illustrations. Confirm the author's role, scope, results, attribution, and publication rights before making any claim. Use metrics only when documented and approved. Withhold testimonials and qualifications until their authenticity and permission can be verified.

## Information architecture and navigation

Retain the current routes and existing category paths. Introduce Portfolio and Work With Me only when their content and operational prerequisites are approved. Keep Resources in the footer or contextual links until there is enough published material to warrant top-level navigation. On narrow screens, retain the site identity, use an accessible menu button, and preserve a direct path to the eight-dimension explorer.

| Proposed surface | Route or treatment | Design intent |
|---|---|---|
| Home | Keep `/` | Short introduction, Octal Network entry, selected verified work, and a quiet path to Work With Me. |
| Knowledge | Keep `/blog/`, `/categories/`, and existing dimension URLs | Articles, tutorials, related work, and curated public learning pathways. Use the existing labels initially. |
| About | Keep `/about/` | Owner-approved professional profile, verifiable skills, publicly releasable evidence, interests, and approved professional links. |
| Portfolio | Add `/portfolio/` and `/portfolio/<slug>/` | Evidence-backed project case studies with links to relevant publications. |
| Research and Learning | Curate in Portfolio and Knowledge first | Separate research, learning notes, and experiments from completed professional work. Consider dedicated collections once there is enough reviewed content. |
| Work With Me | Add `/work-with-me/` | Explain potential engagement areas, who they suit, what context is helpful, and how review works. |
| Resources | Reserve `/resources/` | Free guides and sample templates first. Future downloads, training, and courses require separate approval. |
| Privacy | Keep `/privacy/` | Explain consent and approved contact processing. Keep policy accessible from the footer and any form. |

### Conceptual portfolio view

```text
Octal logo   Home   Blog   Categories   About   Portfolio   Work With Me
-----------------------------------------------------------------------
Portfolio
[All] [Completed work] [Personal project] [Research] [Learning]
[Reviewed case]     [Reviewed case]       [Reviewed collection]
Purpose / role      Purpose / role        Topic / scope
Rights-cleared art  Linked reference      Related knowledge
Read case study     Read case study       Explore collection
-----------------------------------------------------------------------
Privacy   Contact options
```

The mobile view stacks filters and cards in reading order. Use text labels alongside dimension colors, visible keyboard focus, a skip link, meaningful headings, and a wrapping or collapsed navigation. Keep the Octal Network keyboard-operable and retain its existing navigation fallback. WCAG 2.2 AA is an implementation target. Validate keyboard navigation, screen readers, reflow, contrast, touch targets, captions, and reduced motion before launch.

## Portfolio and publishing structures

- **Professional profile:** Keep a consistent public author name and short summary. Link each expertise area to approved public evidence. Use owner-approved links and an authorized public profile image if available. Use neutral descriptions for interests and learning.
- **Portfolio records:** Use a public stable ID, slug, title, summary, evidence category, public role, approved dates or period, dimension and category IDs, related public article IDs, and reviewed public visual references. Leave unsupported fields empty. Keep private rights decisions and source identifiers on the private side.
- **Article view:** Keep the existing canonical article URL, author, date and reading flow. Add a learning objective, optional table of contents, relevant diagrams or screenshots, code with explanations when appropriate, concise takeaways, references, and related public articles. Offer one contextual inquiry link after the educational material when the topic fits reviewed services.
- **Case study view:** Start with the problem and evidence category. Present context, constraints, the owner's verified contribution, approach and decisions, outcomes and limitations, then lessons and references. Show approved before-and-after evidence only after rights and association checks. Clearly caption any reconstructed diagram or conceptual visual.
- **Research or learning view:** Include the question, scope, methods, sources, limitations and revision history. Label hypotheses and experimental outcomes. Link reproducible public material when it is approved and safe.
- **Visual and multimedia treatment:** Use diagrams to teach specific concepts. Serve responsive right-sized images with captions and equivalent text for informative diagrams. Use video posters, captions and transcripts, and avoid autoplay. Re-encode approved public derivatives to strip metadata and review them for sensitive identities, credentials and reconstructable workplace details. Prefer click-to-load media when third-party embeds are eventually approved.

### Conceptual article and inquiry flow

```text
Article title / author / date / dimension
Learning objective          Contents (inline on mobile)
Technical explanation       Figure and caption where useful
Takeaways and sources
Related knowledge               [Ask about this topic]
                                ↓
Work With Me / selected public topic shown and editable
[Type of inquiry] [Email] [Short summary]
Privacy notice and safety guidance   [Send for review]
```

## Work With Me and client inquiries

Present topic-based possibilities, subject to owner review of current scope and availability. Candidate descriptions include technical consulting and troubleshooting, scoped project implementation, research collaboration, training, employment inquiries, and educational-resource feedback. Describe the kind of problem, likely deliverable and prerequisites. The owner approves availability, quotes, pricing, proposals, acceptance, scope and terms. Keep any owner-approved prices and contact channels outside the site until publication is explicitly authorized.

**Initial release:** Use an owner-approved professional email alias or equivalent contact route after a privacy and spam review. Link directly from Work With Me. A contextual article link may preselect an approved topic or a public article identifier. Avoid putting email addresses, free-text descriptions, or personal information in page URLs. Avoid attachments and add clear guidance about secrets, client identifiers, restricted files and personal data. Provide an accessible fallback if the form cannot be used.

**Future private gateway:** Keep Jekyll and GitHub Pages as the public presentation layer. Put form processing and any storage behind a separately approved HTTPS service with narrowly scoped write access. The public site cannot read submitted inquiries. Keep the gateway independent of the Drive, knowledge registry, analytics and publishing identities.

| Step | Proposed behavior |
|---|---|
| Entry | Accept only allowlisted public topic or article IDs and enumerated inquiry types. Revalidate these server-side. Show the selected context before submission. |
| Collect | Require reply address, inquiry type and a short summary with explicit limits. Offer name as optional. Guide users away from restricted material and disable uploads initially. |
| Protect | Require TLS, validate size and format server-side, escape content when displayed, limit abusive requests, use short-lived anti-abuse state, and add accessible challenge alternatives if needed. Prevent email header injection and use origin checks or CSRF defenses as required by the implementation. |
| Review | Route privately to an authorized owner queue. Minimize operational logs and use opaque identifiers. Require MFA for administrative access. Keep any notification to the owner free of message contents if feasible. |
| Respond | Provide a generic page confirmation. The owner decides whether, when, and how to respond. A request never creates a booking, contract, payment, quote, or marketing subscription. |
| Retain | Set retention and deletion rules before launch. A provisional starting point is up to 90 days for inactive inquiries unless ongoing correspondence or legal obligations justify longer retention. Review regional requirements and publish the approved policy. |
| Incident | Disable intake if protection or delivery fails. Offer the approved fallback. Keep recovery and access review separate from publishing. |

Manual approvals are required for outbound communication, newsletter enrollment, external scheduling or CRM tools, analytics vendor changes, payment tooling, contracts and paid services. Leave contact channels and the gateway disabled until approved. No client outreach or campaign publication is automated by this design.

## Marketing and revenue opportunities

Develop a small editorial plan around genuine strengths. Each campaign starts with a rights-cleared public asset such as an article, case study, tutorial or guide. Derive a LinkedIn draft, concise social excerpts, a diagram or a short video from the approved public source. Verify claims and licenses again for each channel, link to the canonical article, caption media, and prepare a draft for owner review. Prefer organic distribution and measured usefulness. The owner approves every publication, paid placement, partnership and outreach action. Approved public content stays independent of private knowledge processing.

| Opportunity | First deliverable | Decision gate |
|---|---|---|
| Employment and collaboration | Verified profile, public portfolio, research collections and an inquiry route | Privately verify claims, contribution and employer permissions. |
| Consulting and implementation | Scope-oriented service descriptions with a route from relevant articles | Owner approves availability, pricing, quoting and agreements. |
| Technical assistance and training | A reviewed sample guide or a small pilot training outline | Review scope, instructional quality, rights and delivery obligations. |
| Guides and templates | Versioned, accessible previews and clear licensing | Review source licenses, file safety, update policy, distribution and support before adding commerce. |
| Courses and paid resources | A curriculum outline with prerequisites, outcomes and accessible sample material | Separate approval for payments, taxes, refunds, accessibility, ongoing support and delivery provider. |

Keep guides and template sources rights-cleared and free of embedded secrets or executable payloads. Provide plain-text or accessible PDF alternatives as appropriate. Put no documents behind intrusive interstitials. Include clear usage rights, limitations, versions and corrections.

## Discovery, SEO, and measurement

Retain Jekyll's existing canonical metadata, sitemap, RSS and article URLs. Write distinctive titles and descriptions. Link dimension, portfolio, and learning pages with descriptive anchors. Publish visible author details and use Person or Article structured data only when supported by the visible facts. Include accurate modification dates and Open Graph previews based on rights-cleared public assets. Avoid ratings markup, fabricated expertise, indexing thin pages or indexable duplicates of campaigns. Include new routes in the sitemap only once the content is approved and navigable. If a future approved route changes, define and verify a redirect.

Retain the existing consent flow and privacy route. Run no optional tracking without explicit consent. Keep the site and contact flow functional when analytics consent is withheld. Start with a minimal event vocabulary and public content context. Prefer low-cardinality aggregate reporting and first-party collection where an approved option exists. Review hosting logs and consent scope before adding measurement.

| Metric | Proposed event or measure | Privacy boundary |
|---|---|---|
| Discovery | Aggregate impressions and search clicks for canonical public pages | Published paths and high-level referral information only. Confirm approved Search Console access. |
| Engagement | Article views, public resource clicks, related-reading clicks | Use public content IDs and fixed event names. Remove query strings, full referring URLs and unique identifiers. |
| Interest | Contextual inquiry click or contact page entry | Use only opaque public routing context and broad service category. |
| Submission | Aggregate successful submissions from backend or opt-in event with no supplied data | Keep secret tokens, message contents, reply addresses and personal data entirely outside analytics. Deduplicate aggregate success counts without tracking a user across surfaces. |
| Commercial outcome | Owner-reviewed periodic counts of suitable inquiries and confirmed engagements | Keep records separate, publish only appropriately aggregated figures and suppress small cohorts. Never transmit personal conversion records to analytics. |

Never fingerprint users, send hidden form values or raw messages to instrumentation, or record recordings and session replays. Validate consent acceptance, refusal and withdrawal, mobile usability and accessibility, minimized logs, data retention, and absence of identifiers or sensitive query strings in captured requests.

## Priorities and phase dependencies

1. **Evidence and design review.** Inventory existing public material and candidate claims. Plan IA, content, navigation and release criteria. Select owner-approved expertise descriptions and observable success metrics. This is the H.1 deliverable.
2. **Public portfolio pilot.** After website approval, refine About and launch a small portfolio with documented review of rights, public claims, stable URLs and accessibility. Design the Work With Me route and contact fallback with synthetic examples before requesting activation.
3. **Validated intake and publishing.** Review privacy, delivery and abuse controls before activating contact. Expand case studies and resources only after provenance and publication gates are approved. Add analytics only after a separate consent and data-flow review.
4. **Distribution and commerce.** After approved public releases, test draft workflows with manual approval. Add downloads, trainings or commerce in separate reviewed phases. Keep clients, agreements, prices and payments under owner control.

| Earlier phase | H.1 dependency |
|---|---|
| A–B | Existing Jekyll navigation, brand, taxonomy and stable canonical URLs. Classification may suggest public related links after review. |
| C.1–C.7 | Private evidence, source relationships, version and rights records, secure multimodal processing. A public profile or manually sourced public pilot may proceed independently once its evidence is approved. |
| D | Editorial relationships, learning series, public portfolio and article mappings. |
| E–F | Grounded claims and media, rights review, confidentiality, technical verification and publication-readiness approval. |
| G–H | Separate publication identity, approvals, deployment and rollback, analytics consent, and controlled automation. |

### Release acceptance and approvals

Before an implementation PR, confirm the owner-approved public profile, launch scope, claims, navigation labels and contact method. Before deployment, test local Jekyll parity, keyboard and mobile flows, canonical metadata, redirects where applicable, consent, context sanitization, inquiry abuse and outage handling, log minimization and deletion. Check links and captions and verify that no private identifiers, assets, or credentials enter the build. Any activation, third-party data flow, purchase, campaign, external message or commercial commitment requires the relevant owner approval.
