# H.2 editor and website settings preview

The local owner console retains Markdown as the saved article format. Formatting controls act on the selected source, with a live, side-by-side preview on wide screens and a stacked preview on narrow devices. The toolbar supports arrow navigation. Ctrl+B or Command+B applies bold, and Ctrl+I or Command+I applies italics. Viewing or restoring a saved revision returns to the article editor.

The preview creates a fixed set of DOM elements and escapes content through text nodes. Inline text, headings, quotes, lists, code fences, dividers and simple pipe tables render locally. Pasted HTML, Markdown URLs and external images stay literal. The editor is a Markdown source editor with visual controls and preview. Full WYSIWYG and full CommonMark parity remain future work.

Settings are private revisioned drafts. The live preview uses only text nodes. Unsaved changes survive navigation inside the studio. The editor keeps them after a failed save or discard request. Restoring history loads the historical configuration as edits, and saving creates a new revision when the configuration changes. Saving settings does not authorize a public site change.

When combined with the H.2 owner-authentication backend, the preview checks the local session before fetching private drafts, settings or review data. API writes include an in-memory CSRF token. Sign-out and private API authorization expiry clear the visible and in-memory editing state. Publication remains a local simulation gated by approval of the saved revision.

## Browser regression

Use local Chromium and a reviewed Playwright installation. Serve only copies of `index.html`, `editor.css` and `editor.js` on loopback, then run:

```bash
node scripts/editorial_dashboard/test_editor.cjs http://127.0.0.1:18867/
```

Use `CHROMIUM_PATH` for an installed system browser. The regression intercepts API calls with synthetic fixtures. It covers sign-in and CSRF, inert article and settings previews, save and review, revision views, settings history and network failures, stale navigation, no external requests, and session cleanup. The smoke test covers desktop and mobile layouts and is not an accessibility certification.
