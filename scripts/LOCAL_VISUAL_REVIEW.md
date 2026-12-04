# Local visual review on Intel macOS

Use the existing rbenv Ruby 3.3.14, Bundler 4.1.1 and Python 3.12.1 setup on the Intel MacBook. Run from the isolated review worktree so another checkout can stay on its current branch.

```sh
git fetch origin development/consolidated-private-pilot
git merge --ff-only origin/development/consolidated-private-pilot
eval "$(rbenv init - bash)"
export RBENV_VERSION=3.3.14
ruby --version
bundle _4.1.1_ --version
export BUNDLE_PATH="$HOME/.local/share/dbb-review/bundle"
export BUNDLE_FROZEN=true
bundle _4.1.1_ install
JEKYLL_ENV=production bundle _4.1.1_ exec jekyll serve --host 127.0.0.1 --port 4000 --destination /tmp/dbb-public-visual-review
```

Run the fast-forward only from a development review worktree tracking the pilot branch. Keep `Gemfile.lock` intact and the gem directory outside the site source. Jekyll 3.10 uses the exclusions listed in `_config.yml`.

Open **http://127.0.0.1:4000/**. Try the Octal Network button, the Knowledge Library search, a dimension page, and About & Portfolio. The public build uses the actual published article records and taxonomy. Sample material is confined to the private demonstration.

In a second Terminal at the repository root, run:

```sh
python3.12 --version
python3.12 -m venv /tmp/dbb-visual-venv
/tmp/dbb-visual-venv/bin/python -m pip install --require-hashes -r scripts/requirements-phase-c.txt
PYTHONPATH=scripts /tmp/dbb-visual-venv/bin/python -m editorial_dashboard.visual_demo --port 8767
```

Open **http://127.0.0.1:8767/** without query parameters and paste the temporary owner secret printed in Terminal. Open **Source Library**, **Review Queue**, **Media Library**, and **Private Content Catalog** to browse the labeled fixtures. In **Draft Articles**, choose **Visual editing** or **Preview**. The temporary workspace is removed when the process exits, and the draft editor continues to save Markdown. Use Control-C in each Terminal to stop its server.

The sample workspace starts from a new temporary SQLite database on every run. The Studio connects to no Google account, model, publishing destination or hosting service. The public Jekyll server excludes scripts and all sample data.

## Owner acceptance checklist

Use the synthetic workspace above. For each check record the Git hash, macOS and browser versions, viewport or zoom, expected and actual result, and pass, fail or blocked. Keep any evidence local and synthetic. Mark commissioning dependencies separately from software acceptance.

| Area | Exercise | Pass condition |
| --- | --- | --- |
| Public navigation | Check the Octal Network and all eight dimension pages. Follow a learning path and a published article from the Knowledge Library. | Labels and canonical URLs stay stable. Navigation remains usable at desktop, tablet and mobile widths. |
| Privacy | Use a fresh profile to reject optional analytics, reload, and revisit consent from the footer. | The choice persists, can be changed, and rejecting consent keeps optional analytics off. |
| Keyboard | With macOS Keyboard Navigation enabled, use Tab, Shift-Tab, Enter, Space and Escape. Try the skip link, mobile navigation, a wide article table, and Studio edit and compare controls. | Focus is visible and ordered. The skip link reaches the main landmark, the wide table scrolls from its labeled region, and dialogs or mode changes leave focus in a useful location. |
| VoiceOver | Toggle VoiceOver with Command-F5. Use Control-Option-Right Arrow and the Control-Option-U rotor to inspect landmarks, headings and controls. Check the editor, validation errors, save status, image alt text and revision comparison. | Labels and reading order make sense. State and errors can be understood without sight. Record any unexpected announcements verbatim using synthetic data only. |
| Zoom and appearance | Test browser zoom at 200% and 400%, and use system reduced motion and increased contrast where available. | Controls and content remain readable and reachable. Horizontal scrolling is limited to bounded regions such as wide tables. |
| Lossless editing | Open a sample draft. Compare Markdown before and after visual link, raster alternative text, fence and table edits. Open the raster in a second signed-out browser. | Only intended Markdown changes. Links stay inert in the editor and the private raster request is denied when signed out. |
| Claims and media | Review the fixture lesson and try an altered quantity, negation or unsupported paraphrase. Inspect example transcript timing and provenance. | Unsupported text stays held. Speech evidence remains provisional and traceable to its revision. |
| Release and index | Use the synthetic routing draft. Approve one revision, edit it, verify that the stale approval cannot stage it, then explicitly stage the newly reviewed revision. Synchronize and archive the local sample index. | Edit invalidates prior approval. Only the exact reviewed revision enters the preview. Archive removes the sample from discovery. Nothing leaves loopback. |
| Recovery | Run the opt-in native sandbox regression below. | Unexpected output, body tampering, corrupt manifest and concurrent index changes fail closed. A fresh rehearsal reconstructs the staged release. |

Run the checklist in current Safari and Firefox on the Intel MacBook where available. Safari with VoiceOver is a separate manual check from Playwright WebKit. When approved Playwright engines and the pinned axe bundle are installed, repeat the editor and accessibility scripts documented in [website acceptance](WEBSITE_REHEARSAL_ACCEPTANCE.md) with `DBB_BROWSER_ENGINE=firefox` and `DBB_BROWSER_ENGINE=webkit`. An automated pass does not resolve a manual failure.

```sh
DBB_JEKYLL_REHEARSAL=1 PYTHONPATH=scripts /tmp/dbb-visual-venv/bin/python \
  -m unittest discover -s scripts/tests -p test_preview_index.py -v
```

Finish local acceptance by capturing the open failures, decisions and approvals in [PLATFORM_ACCEPTANCE.md](PLATFORM_ACCEPTANCE.md). Keep production hosting, live Drive and AI access, and public release separately gated.
