"""Build an isolated website from privately staged synthetic releases."""

from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from release_validation.gate import _UNSAFE_MARKUP, _has_control, _valid_route
from .preview_index import _read_index, _write_discovery_fixture
from .publication import ReleaseRejected
from .storage import connect


ROOT = Path(__file__).resolve().parents[2]
LAYOUT = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>{{ page.seo_title | escape }}</title>
<meta name="robots" content="noindex, nofollow">
<meta name="description" content="{{ page.description | escape }}">
<link rel="canonical" href="https://preview.invalid{{ page.url | escape }}">
<main><h1>{{ page.title | escape }}</h1>{{ content }}</main></html>
"""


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
        manifest = json.loads((output / "master-index.json").read_text(encoding="utf-8"))
        active = [entry for entry, _, _ in snapshot if entry["status"] == "preview"]
        if manifest != {"articles": active} or _site_snapshot() != snapshot:
            raise ReleaseRejected("website_rehearsal_index_drift")
        for entry, _, _ in snapshot:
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
            if (f"<h1>{title}</h1>" not in text or f"<title>{seo_title}</title>" not in text
                    or f'href="https://preview.invalid{route}"' not in text
                    or 'content="noindex, nofollow"' not in text):
                raise ReleaseRejected("website_rehearsal_metadata_mismatch")
        return {"routes_verified": len(active), "archived": len(snapshot) - len(active),
                "index_sha256": sha256((output / "master-index.json").read_bytes()).hexdigest()}
