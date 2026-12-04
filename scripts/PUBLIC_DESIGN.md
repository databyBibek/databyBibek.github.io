# Futuristic public design

## Design system

The default surface is deep space navy. Elevated surfaces, electric blue, teal and digital violet distinguish hierarchy, navigation and focus. Light reading mode persists locally independently of analytics consent. System font fallbacks work without fetching fonts. The hero uses the original Octal mark and a lightweight geometric eight-node illustration.

The homepage, search, category view, dimension pages, learning paths, profile, contact, privacy and article pages share one theme. Archive and tags live in the Knowledge Library. Projects and research use existing dimension and portfolio routes. Featured articles appear only when a published post opts in.

## Publishing presentation

The site's public projection comes from Jekyll's published posts and reviewed taxonomy. Add approved posts through the existing release process. Use stable `dimension` and `knowledge_category` values, display `categories`, and searchable `tags`. The homepage, dimension landing pages, category directory, library search, chronological archive, tag listings, feed and sitemap update on build. To publish a new category, follow the existing taxonomy review process and preserve established IDs and anchor labels. Learning sequences remain curated in `_data/learning_paths.yml` with links checked against the public catalog.

Use `featured: true` for approved homepage selection and `last_modified_at` when an updated date is publishable. Keep references and revision notes in the publicly approved article. Use Kramdown heading IDs for the reading outline, fenced code for Rouge, ordinary Markdown tables for bounded horizontal scrolling, and blockquotes for technical cautions. The article layout supports tutorials, case studies, diagrams and learning series without separate shells.

Use reviewed local derivative images. Optional cover metadata is `cover`, `cover_alt`, `cover_width`, `cover_height` and `cover_caption`. Use `/assets/images/` paths, specify intrinsic size, and distinguish conceptual diagrams from verified project evidence in the caption. Prefer imagery that adds professional or explanatory value. Strip restricted metadata before release and maintain the existing rights review.

## Owner review

Use the [Intel MacBook walkthrough](LOCAL_VISUAL_REVIEW.md). Verify both themes in Safari and Firefox, VoiceOver heading and landmark navigation, optional analytics, narrow layout, article copy buttons and the archive. Public presentation uses published material only. The Studio and exact-revision release rehearsal remain separate.

For a reviewed subcategory, add its stable ID under the parent category's `subcategories` mapping. Its optional learning series can reference approved posts by public `article_id` or canonical URL. The dimension layout resolves references against `site.posts` and omits unresolved steps. The category directory remains based on published post labels, while the dimension pages show the reviewed taxonomy.

The browser check uses three viewport sizes and a pinned axe-core 4.10.3 bundle. It exercises the keyboard network, search, article outlines and persisted theme choice. For a disposable expansion build, set `DBB_EXPANSION_URL` to its loopback origin before running the browser check. Use the fixture names expected by the test. This run also checks copy-to-clipboard on a syntax-highlighted fixture.

## Verification

Production-mode Jekyll 3.10 built with its frozen lockfile. The 212-test Python regression suite and actionlint passed. Chromium verified the public routes, all eight dimensions, keyboard network activation, search and light-theme persistence at 1440, 820 and 390 pixels. The 35 automated axe scans reported zero rule violations. The existing Studio browser workflow passed at all three widths.

A disposable fixture verified a new article, taxonomy category, subcategory, learning series, feature flag and tag. The article appeared in the feed and sitemap. Its cover, highlighted code and clipboard button worked, and the unresolved series reference was omitted. The actual build retained both Search Console verification files and the canonical article URL. Its output contained no fixture, SQLite database or scripts directory.

In the final Chromium loopback run, homepage load completed in 68–87 ms, with approximately 68 KiB transferred. These are local development measurements. Field Core Web Vitals and a full manual Safari, Firefox and VoiceOver review on the Intel MacBook remain pending. Keep professional content and standalone destinations conditional on approved public material.

The category directory now lists the eight dimensions and their approved taxonomy even when the publication library is sparse. See the [owner-operated GitHub Pages release procedure](DAILY_PUBLISHING.md) for the design release, daily Markdown review and correction process.

## Owner-directed visual correction

The homepage uses the specified Engineering · Knowledge · Innovation eyebrow, practical-experience description and two direct actions. The consolidated masthead wraps on smaller screens. Eight dimension accents connect the keyboard-operated orbit to the technical icons and exploration affordances on the cards. The orbit scan is finite and disabled under reduced motion. Shared article cards show a local cover when the published metadata provides alternative text and dimensions. Otherwise they use a decorative dimension schematic. Public release remains subject to owner approval of the rendered design.
