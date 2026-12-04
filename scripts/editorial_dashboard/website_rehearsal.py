"""Build an isolated website from privately staged synthetic releases."""

from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from release_validation.gate import _HEADING, _UNSAFE_MARKUP, _has_control, _normalize, _valid_route
from .preview_index import _read_index, _write_discovery_fixture
from .publication import ReleaseRejected
from .storage import connect


ROOT = Path(__file__).resolve().parents[2]
LAYOUT = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>{{ page.seo_title | escape }}</title>
<meta name="robots" content="noindex, nofollow">
<meta name="description" content="{{ page.description | escape }}">
<link rel="canonical" href="https://preview.invalid{{ page.url | escape }}">
<main><h1>{{ page.title | escape }}</h1><article>{{ content }}</article></main></html>
"""


class _RenderedBody(HTMLParser):
    HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
    BLOCKS = HEADINGS | {"p", "br"}

    def __init__(self):
        super().__init__()
        self.article_count = 0
        self.inside_article = False
        self.parts = []
        self.unexpected_markup = False

    def handle_starttag(self, tag, attrs):
        if tag == "article":
            self.article_count += 1
            self.inside_article = True
        if self.inside_article:
            allowed_attributes = {"id"} if tag in self.HEADINGS else set()
            if tag not in self.BLOCKS | {"article"} or any(name not in allowed_attributes for name, _ in attrs):
                self.unexpected_markup = True
            if tag in self.BLOCKS:
                self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag == "article":
            self.inside_article = False

    def handle_data(self, data):
        if self.inside_article:
            self.parts.append(data)


def _body_matches(rendered, markdown):
    parser = _RenderedBody()
    parser.feed(rendered)
    parser.close()
    approved = " ".join(line.lstrip("# ") if _HEADING.fullmatch(line) else line
                        for line in markdown.splitlines())
    # Kramdown changes straight quotes, dashes and ellipses for display.
    punctuation = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                                 "–": "--", "—": "---", "…": "..."})
    rendered_text = _normalize("".join(parser.parts).translate(punctuation))
    return (parser.article_count == 1 and not parser.inside_article and not parser.unexpected_markup
            and rendered_text == _normalize(approved.translate(punctuation)))


def _site_snapshot():
    with connect() as db:
        db.execute("BEGIN")
        return _read_index(db, include_packages=True)


def _prepare(root, snapshot):
    layouts = root / "_layouts"
    layouts.mkdir()
    (layouts / "review.html").write_text(LAYOUT, encoding="utf-8")
    config = root / "_config.yml"
    config.write_text("safe: true\nmarkdown: kramdown\nexclude: [output]\n", encoding="utf-8")
    for index, (entry, markdown, _) in enumerate(snapshot):
        if entry["status"] == "archived":
            continue
        route = entry["canonical_path"]
        if (not _valid_route(route) or _has_control(markdown, multiline=True)
                or _UNSAFE_MARKUP.search(markdown)):
            raise ReleaseRejected("invalid_website_rehearsal_package")
        front_matter = {
            "layout": "review", "title": entry["title"],
            "seo_title": entry["metadata"]["seo_title"] or entry["title"],
            "permalink": route, "description": entry["metadata"]["seo_description"],
        }
        # JSON scalars are safe YAML front matter. The approved body has no Liquid/HTML constructs.
        yaml = "\n".join(f"{name}: {json.dumps(value, ensure_ascii=True)}" for name, value in front_matter.items())
        (root / f"fixture-{index}.md").write_text(f"---\n{yaml}\n---\n\n{markdown}\n", encoding="utf-8")
    _write_discovery_fixture(root, (entry for entry, _, _ in snapshot))
    return config


def _build(root, output, config):
    environment = {key: os.environ[key] for key in ("PATH", "BUNDLE_PATH") if key in os.environ}
    environment.update({"HOME": str(root), "BUNDLE_GEMFILE": str(ROOT / "Gemfile"),
                        "BUNDLE_FROZEN": "true", "JEKYLL_ENV": "production"})
    try:
        subprocess.run(
            ["bundle", "_4.1.1_", "exec", "jekyll", "build", "--safe", "--source", str(root),
             "--destination", str(output), "--config", str(config)],
            env=environment, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        raise ReleaseRejected("isolated_website_build_failed") from None


def rehearse_website(*, build=_build):
    """Verify a disposable noindex website. It has no publication or deployment destination."""
    snapshot = _site_snapshot()
    if len(snapshot) > 100:
        raise ReleaseRejected("website_rehearsal_capacity")
    with TemporaryDirectory(prefix="dbb-website-rehearsal-") as directory:
        root = Path(directory)
        output = root / "output"
        config = _prepare(root, snapshot)
        build(root, output, config)
        active = [entry for entry, _, _ in snapshot if entry["status"] == "preview"]
        if not output.is_dir() or output.is_symlink():
            raise ReleaseRejected("unsafe_website_rehearsal_output")
        expected = {Path("master-index.json")}
        expected.update(Path(entry["canonical_path"].strip("/")) / "index.html" for entry in active)
        actual = set()
        for path in output.rglob("*"):
            if path.is_symlink() or (not path.is_dir() and not path.is_file()):
                raise ReleaseRejected("unsafe_website_rehearsal_output")
            if path.is_file():
                actual.add(path.relative_to(output))
        if actual - expected:
            raise ReleaseRejected("unexpected_website_rehearsal_output")
        try:
            manifest_bytes = (output / "master-index.json").read_bytes()
            manifest = json.loads(manifest_bytes.decode("utf-8"))
        except (OSError, ValueError):
            raise ReleaseRejected("invalid_website_rehearsal_manifest") from None
        if manifest != {"articles": active}:
            raise ReleaseRejected("website_rehearsal_index_drift")
        for entry, markdown, _ in snapshot:
            route = entry["canonical_path"]
            if not _valid_route(route):
                raise ReleaseRejected("invalid_website_rehearsal_package")
            page = output / route.strip("/") / "index.html"
            if entry["status"] == "archived":
                if page.exists():
                    raise ReleaseRejected("archived_website_route_present")
                continue
            if not page.is_file() or not page.resolve().is_relative_to(output.resolve()):
                raise ReleaseRejected("missing_website_rehearsal_route")
            text = page.read_text(encoding="utf-8")
            title = escape(entry["title"], quote=False)
            seo_title = escape(entry["metadata"]["seo_title"] or entry["title"], quote=False)
            description = escape(entry["metadata"]["seo_description"]).replace("&#x27;", "&#39;")
            if (f"<h1>{title}</h1>" not in text or f"<title>{seo_title}</title>" not in text
                    or f'href="https://preview.invalid{route}"' not in text
                    or f'<meta name="description" content="{description}">' not in text
                    or 'content="noindex, nofollow"' not in text):
                raise ReleaseRejected("website_rehearsal_metadata_mismatch")
            if not _body_matches(text, markdown):
                raise ReleaseRejected("website_rehearsal_body_mismatch")
        if _site_snapshot() != snapshot:
            raise ReleaseRejected("website_rehearsal_index_drift")
        return {"routes_verified": len(active), "archived": len(snapshot) - len(active),
                "index_sha256": sha256(manifest_bytes).hexdigest()}
