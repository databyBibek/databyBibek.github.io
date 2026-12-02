# Disposable website and browser acceptance

## Release-to-website rehearsal

The private index now supplies a single consistent SQLite snapshot containing approved release text, metadata and package hashes. The rehearsal writes only staged derivatives and a minimized discovery manifest to a fresh temporary directory. It builds an isolated Jekyll website in safe mode with a noindex directive and the reserved `preview.invalid` host. It compares the finished manifest and canonical routes against the snapshot and rereads the private index to detect changes made during the build. Archival removes the fixture route and manifest entry. The directory is discarded on exit. No actual Jekyll checkout, production branch or public index is written.

With the existing Ruby/Bundler environment available, run:

```sh
DBB_JEKYLL_REHEARSAL=1 PYTHONPATH=scripts python -m unittest discover -s scripts/tests -p test_preview_index.py -v
```

The native test creates a fixture release, verifies an isolated article at its canonical path, injects an archival change during another build to force drift rejection, and then confirms the archive is absent in a fresh build. The sandbox previews previously authorized samples. A production publishing destination, deployment and independently authenticated release remain separately gated.

## Fenced code editing

The visual editor can render supported backtick-fenced code and retain the exact opening fence, language label, closing fence, line breaks and text. It serializes that code back to Markdown. Unsupported structures, pasted markup and ambiguous edits remain constrained by the existing lossless round-trip rule. Rich visual tables and complex constructs still use Markdown.

## Automated accessibility audit

Inspect the existing public site and synthetic Studio at loopback URLs. The reproducible browser script takes an unmodified axe-core 4.10.3 `axe.min.js` file, checks its hash, and runs WCAG 2.1 A/AA-tagged rules at 390×844. The setup injects the audit script in a test context alone. The application's actual CSP is unchanged.

```sh
node scripts/editorial_dashboard/test_accessibility.cjs http://127.0.0.1:4000 http://127.0.0.1:8767 /path/to/axe.min.js
```

Set `DBB_VISUAL_DEMO_SECRET` to the synthetic Studio secret and use the same secret for startup. Optionally set `CHROMIUM_PATH`. The axe npm tarball integrity is `sha512-Xm7bpRXnDSX2YE2YFfBk2FnF0ep6tmG7xPh8iHee8MIcrgq762Nkce856dYtJYLkuIoYZvGfTs/PbZhideTcEg==`. The browser script does not acquire dependencies.

The first scan found inadequate contrast in the current dimension breadcrumb and a horizontally scrollable article table without a keyboard focus target. The breadcrumb color now uses darker text. The table sits in a labeled region that becomes a tab stop when it overflows. This scoped automated audit cannot establish full WCAG conformance. Manual assistive-technology and cross-engine review remain open.

## Visual table follow-up

Canonical Markdown pipe tables with a consistent number of cells can now enter visual mode. The serializer preserves separator alignment markers and existing inline formatting. Chromium edited a real cell and checked the exact resulting Markdown. Ragged rows, merged cells, multiline cells, and pasted markup remain outside the supported subset. The editor falls back to Markdown or holds a change when it cannot round-trip without loss.

## Visual references and rendered-body integrity

The Studio can render and round-trip simple HTTPS links and canonical site paths. Links remain inert inside the editor. The image subset accepts an authenticated private raster route with a digest-shaped identifier and requires alternative text. Browser acceptance loads a real synthetic asset, checks that the corresponding anonymous request returns HTTP 401 and compares the exact Markdown at three viewport sizes.

The sandbox verifies the visible rendered article body and SEO description as well as the existing title, index and route checks. It normalizes display whitespace and Kramdown typography. Three injected faults changed rendered text, corrupted the manifest and archived an index entry while the build ran. The checks rejected each inconsistent result, and a new run rendered a fresh snapshot. This exercises restart from the durable private index.

The broader axe scan now checks 11 states at each of 1440, 768 and 390 pixels. It also activates the skip link by keyboard. All 33 Chromium scans passed after the Categories and Privacy fixes. Set `DBB_BROWSER_ENGINE=firefox` or `DBB_BROWSER_ENGINE=webkit` to run either Studio browser script with a locally installed Playwright engine. Both browser downloads returned HTTP 403 in the development environment. Cross-engine behavior and manual assistive-technology review remain open.
