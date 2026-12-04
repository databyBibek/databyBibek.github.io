"""Start a loopback Studio with a temporary SQLite database and labeled sample data."""

from base64 import b64encode
import argparse
import os
from pathlib import Path
from secrets import token_urlsafe
from shutil import copyfile
from tempfile import TemporaryDirectory
from time import time

from grounded_drafts.concept_render import render_concept
from grounded_drafts.contracts import ConceptTheme, ConceptualVisualDraft, EvidenceRef
from grounded_drafts.engine import CONCEPTS
from private_library.contracts import Page
from private_operations.scheduler import OfflineScheduler
from private_pilot.offline_queue import MIME, extract, initialize
from private_pilot.multimodal_demo import NETWORK, run_multimodal_demo
from release_validation.gate import Claim, Evidence, ReleaseCandidate

from . import serve, storage
from .catalog import save_catalog
from .owner_auth import OwnerAuth
from .inquiries import seed_inquiry
from .media_catalog import import_synthetic_raster
from .review import transition


def _seed():
    serve.initialize()
    serve.initialize_review()
    serve.initialize_settings()
    seed_inquiry()
    storage.save_draft(
        "Sample · Queue capacity planning for an intake worker",
        "## Start with the workload\n\nMeasure arrival rate, processing time and tolerable queue age. "
        "A queue can absorb short bursts while a bounded worker protects the host.\n\n"
        "## Choose a recovery strategy\n\nUse short leases and retry transient errors with backoff. "
        "Review exhausted work before restarting it.\n\n"
        "This article is synthetic demonstration content.",
        1,
    )
    draft = storage.create_draft(
        "Sample · Comparing encrypted SQLite snapshots",
        "## Recovery checklist\n\nVerify integrity after restoring into an isolated directory. "
        "Keep the old writer fenced during the exercise.\n\nSynthetic demonstration content.",
    )
    transition(draft["id"], 1, "submit")
    storage.create_draft(
        "Sample · Document evidence and page locators",
        "Capture the page and revision alongside each excerpt. "
        "Synthetic demonstration content.",
    )
    concept = ConceptualVisualDraft(
        *CONCEPTS[ConceptTheme.FICTIONAL_NETWORK], (EvidenceRef("sample", "1", "fixture", Page(1)),)
    )
    png = render_concept(concept)
    asset = import_synthetic_raster(b64encode(png).decode("ascii"), synthetic=True)["asset_id"]
    save_catalog("media", "sample-switch-cabinet", {
        "title": "Sample · Conceptual network flow", "alt": concept.alt_text,
        "caption": concept.caption, "private_asset_id": asset,
    }, 0)
    save_catalog("pages", "sample-lab-notes", {
        "title": "Sample · Lab notes", "markdown": "This is a synthetic page draft.",
        "seo_title": "", "description": "",
    }, 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8767)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    provided = os.environ.pop("DBB_VISUAL_DEMO_SECRET", None)
    secret = provided or token_urlsafe(32)
    auth = OwnerAuth(secret)
    with TemporaryDirectory(prefix="dbb-studio-demo-") as directory:
        root = Path(directory).resolve()
        storage.ROOT = root / "state"
        storage.DATABASE = storage.ROOT / "demo.sqlite3"
        _seed()
        static = root / "ui"
        static.mkdir(mode=0o700)
        for route in serve.STATIC_ROUTES - {"/"}:
            name = route.lstrip("/")
            copyfile(serve.ROOT / name, static / name)
        queue_path = root / "offline-queue.sqlite3"
        with OfflineScheduler(queue_path, supported_mime_types=MIME, clock=time) as queue:
            initialize(queue)
            queue.run_due(extract)
        registry_path = root / "sample-intake.sqlite3"
        intake = run_multimodal_demo(registry_path, editor_database=storage.DATABASE)
        relationships = intake.pop("relationship_ids")
        taxonomy_id = intake.pop("taxonomy_proposal_id")
        draft_id = intake.pop("demo_draft_id")
        text = NETWORK.replace(b"30 seconds", b"60 seconds").decode("ascii")
        candidate = ReleaseCandidate(
            "synthetic-network-acceptance", "Sample routing validation", text, "/blog/sample-routing-validation/",
            (Claim(text, ("synthetic-reference",)),),
            (Evidence("synthetic-reference", text, "https://example.org/synthetic-routing", True, True),),
        )
        with serve.make_server(auth, static, address=(serve.LOOPBACK, args.port),
                               visual_review=True, intake_report=intake, demo_release=(draft_id, candidate),
                               demo_enrichment=(registry_path, relationships), offline_queue_path=queue_path, demo_taxonomy=(registry_path, taxonomy_id)) as server:
            print(server.origin, flush=True)
            if provided is None:
                print("Temporary owner secret:", secret, flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
