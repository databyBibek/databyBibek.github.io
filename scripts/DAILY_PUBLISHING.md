# Owner-operated GitHub Pages release

The interim publishing path uses the existing GitHub Pages site and reviewed Markdown. It needs no hosted Studio, Drive access or AI automation. Assume that any commit pushed to this public repository can be read immediately, even on a branch. Keep drafts, original source material, private evidence and sensitive assets in the existing private workspace.

## Design release

1. Preview the exact development commit using the [Intel MacBook instructions](LOCAL_VISUAL_REVIEW.md). Check both themes, the eight dimension links, existing article routes, consent and the small-library layout.
2. In GitHub Pages settings, confirm the current publication source and repository settings. If the site uses the root of `main`, keep that configuration. If the source is different, use the existing reviewed deployment path and resolve the mismatch before merging.
3. Open or update a design-only pull request targeting `main`. Review the diff and passing checks. The owner explicitly authorizes the exact reviewed revision and performs the production merge. If the reviewed revision changes, review and authorize it again.
4. Check the Pages build and verify the public homepage, Knowledge Library, existing article URL, privacy and cookie settings, sitemap and Atom feed. If rollback is needed, prepare an owner-reviewed revert and confirm that Pages rebuilt successfully.

## Daily article release

1. Prepare one article privately. Establish publication rights for text, images, code and examples. Validate claims against primary or otherwise reliable sources, run any tutorial locally and identify uncertainty. Remove confidential details, unpublished research, credentials, personal data, private source links and restricted metadata. Keep the working article and unpublished evidence in private storage.
2. Start from current public `main` after the design merge. Create a local branch. Add only the final candidate and eligible assets. Use the existing date-permalink convention and an approved dimension and category. Propose new taxonomy entries separately for review. Set `featured: true` only for an intentional homepage selection.
3. Build and preview locally with Jekyll. Review the exact rendered page, diff, metadata, accessibility, asset rights, canonical URL, category and search placement. Check timestamps in Asia/Kathmandu. The current site has future posts disabled, so choose a date eligible for the intended build.
4. The owner authorizes the exact article and assets **before uploading a branch to GitHub**. That authorization covers disclosure to the public repository. Push only the reviewed commit and open a pull request. Review the exact pull request head and obtain explicit owner release authorization before merging. Repeat the relevant review and authorization when bytes change. Studio rehearsal alone grants no public release authority.
5. Verify the live URL, search, dimension, archive, feed and sitemap after Pages completes. Keep private records of the approved commit, source references, published URL and any corrections. For corrections keep the original filename and permalink, and use `last_modified_at` when appropriate. If exposure occurs, notify the owner and remediate the disclosure. A revert cannot remove previously disclosed material from public history or caches.

Example article front matter for local preparation. Replace every sample value and confirm the category mapping before approval.

```yaml
---
title: "Descriptive article title"
description: "A concise, accurate public summary"
dimension: D01
knowledge_category: D01-networking-fundamentals
categories: [Networking Fundamentals]
tags: [networking]
---
```

## Deferred enhancements

Manual Safari, Firefox and VoiceOver acceptance remains an owner review task. Collect field performance after release. Add richer project and research sections when approved public material exists. Keep live AI, hosted private services and unattended workflows behind their existing commissioning decisions.
