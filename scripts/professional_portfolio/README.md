# Phase H — Professional portfolio and inquiry preview

This standalone prototype follows the [H.1 design](../PHASE_H1.md). It reuses the existing Data by Bibek logo, Octal Network identity, eight stable dimension IDs and public About-page focus areas. The three case outlines describe synthetic scenarios and include no client information, professional claims or measured results.

## Run locally

Use Python 3.12 or later. The preview binds to the local loopback address and stages only the three preview files and the existing logo in a temporary directory. Stop it with Ctrl+C to remove that directory.

```bash
python3 scripts/professional_portfolio/serve.py
```

Open `http://127.0.0.1:8766/`. If needed, select an alternate port with `--port`. No production route is introduced. The Jekyll configuration excludes the entire `scripts/` directory.

## Preview behavior and boundaries

The portfolio filter has all eight dimensions and announces visible sample counts. Native expandable outlines show evidence level, question and validation plan. A contextual link fills the sample topic and gives keyboard focus to Work With Me. The preview accepts only predefined inquiry types and dimensions. Submitting displays a local routing summary and clears it when selections change. It accepts no names, email addresses, client messages or files. It has no application storage, server write route, analytics, external requests or contact capability. Content Security Policy disables outbound connections, form submissions and framing. Preview responses discourage indexing and client caching.

Before any public implementation, replace synthetic examples with owner-approved, rights-cleared public evidence and verify content, canonical URLs, accessibility and mobile behavior. A separately reviewed intake identity, retention policy and secure gateway are prerequisites to collecting inquiries. Analytics, campaigns, client outreach, pricing, quotations, terms and publication remain approval-gated.

## Verification

With local Playwright and Chromium already available, run the following. Use `CHROMIUM_PATH` to point to an installed browser if Playwright's bundled browser is unavailable.

```bash
node scripts/professional_portfolio/test_preview.cjs http://127.0.0.1:8766/
```

Checks cover four desktop and mobile viewport sizes, keyboard focus, all eight filter IDs, empty states, contextual inquiry selection and clearing, no trailing requests on preview submission, no browser persistence, response headers, denied POST requests and no checkout file exposure. This is a smoke test and does not certify accessibility.
