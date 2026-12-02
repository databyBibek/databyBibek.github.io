# Build the illustrated development edition

`MASTER.md` is the curated narrative. `assemble.py` adds a fixed list of historical engineering reports whose provenance stays visible in the edition. The generated Markdown, illustrated DOCX and rendered PDF are review artifacts held outside the Jekyll checkout.

Run `python scripts/project_book/assemble.py /tmp/dbb-book/MASTER.md` after creating the destination. Copy the corresponding browser captures and rendered diagrams into `screens/` and `figures/` next to the assembled master. The editable-source bundle contains those exact local assets. In that folder:

```sh
pandoc MASTER.md --toc --toc-depth=2 -o project-book.docx
pandoc MASTER.md --standalone --toc --toc-depth=2 --css book.css --embed-resources -o project-book.html
```

Print the HTML to PDF using Chromium on a loopback-only static server with A4 pages, print backgrounds and CSS page sizing. Confirm the rendered figures and inspect page count and text with `pdfinfo` and `pdftotext`. Include independently verified local results as they become available. The current acceptance tracker supersedes status claims embedded in historical appendices.
