"""Local authenticated synthetic editorial dashboard."""

from functools import partial
from hmac import compare_digest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sqlite3
from shutil import copyfile
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

if not __package__:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "editorial_dashboard"

from .activity import recent_activity
from .catalog import catalog_history, list_catalog, save_catalog
from .inquiries import list_inquiries, update_inquiry
from .media_catalog import import_synthetic_raster, read_private_raster
from .owner_auth import LoginThrottled, OwnerAuth, SECRET_ENV, cookie_token, session_cookie
from .preview_index import IndexAction, IndexMetadata, index_digest, preview_master_index, synchronize_index, synchronized_index_target
from .publication import OwnerAction, ReleaseRejected, preview_content_index, stage_owner_release, staged_content_index
from release_validation.gate import digest_candidate
from private_library.relationship_contracts import Evidence
from private_library.taxonomy_proposals import read_taxonomy_proposal, review_taxonomy_proposal
from private_operations.intake import SyntheticOperationsRegistry
from private_operations.scheduler import read_queue_snapshot
from time import time
from .review import get_review, initialize_review, transition
from .storage import create_draft, get_draft, get_revisions, initialize, list_drafts, save_draft
from .website_settings import get_settings, initialize_settings, save_settings, settings_history


ROOT = Path(__file__).resolve().parent
LOOPBACK = "127.0.0.1"
PORT = 8767
MAX_BODY_BYTES = 500_000
FORM_ROUTES = {"/api/draft", "/api/drafts", "/api/review", "/api/settings", "/api/catalog"}
WRITE_ROUTES = FORM_ROUTES | {"/api/inquiries", "/api/catalog-media"}
READ_ROUTES = FORM_ROUTES | {"/api/inquiries", "/api/studio-overview", "/api/private-raster", "/api/studio-activity", "/api/offline-queue", "/api/demo-enrichment", "/api/demo-taxonomy", "/api/staged-releases", "/api/preview-index", "/api/catalog-items", "/api/settings-history", "/api/review-queue", "/api/revisions"}
STATIC_ROUTES = {"/", "/index.html", "/editor.css", "/editor.js", "/catalog.html", "/catalog.js"}


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def reject_constant(value):
    raise ValueError


class Handler(SimpleHTTPRequestHandler):
    timeout = 5

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; img-src 'self'; "
            "script-src 'self'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'none'"
        )
        super().end_headers()

    def log_message(self, format, *args):
        pass

    def respond(self, data, status=200, *, cookie=None):
        payload = json.dumps(data).encode("utf-8")
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def valid_boundary(self, *, mutation=False):
        hosts = self.headers.get_all("Host", [])
        origins = self.headers.get_all("Origin", [])
        fetch_sites = self.headers.get_all("Sec-Fetch-Site", [])
        if fetch_sites not in ([], ["same-origin"], ["none"]):
            return False
        return (
            hosts == [self.server.authority]
            and (origins == [self.server.origin] or not mutation and not origins)
        )

    def request_url(self):
        if not self.path.startswith("/") or self.path.startswith("//"):
            raise ValueError
        url = urlsplit(self.path)
        if url.netloc or url.scheme or url.fragment:
            raise ValueError
        return url

    def token(self):
        return cookie_token(self.headers.get_all("Cookie", []))

    def session(self):
        return self.server.owner_auth.session(self.token())

    def json_body(self, *, limit=MAX_BODY_BYTES):
        lengths = self.headers.get_all("Content-Length", [])
        if (
            self.headers.get_all("Transfer-Encoding", [])
            or self.headers.get_all("Content-Type", []) != ["application/json"]
            or len(lengths) != 1
            or not re.fullmatch(r"[1-9][0-9]{0,5}", lengths[0])
        ):
            raise ValueError
        length = int(lengths[0])
        if length > limit:
            raise OverflowError
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields, parse_constant=reject_constant)
        if not isinstance(payload, dict):
            raise ValueError
        return payload

    def do_HEAD(self):
        self.send_error(405)

    def do_GET(self):
        if not self.valid_boundary():
            self.respond({"error": "Request rejected"}, 403)
            return
        try:
            url = self.request_url()
        except ValueError:
            self.respond({"error": "Invalid request"}, 400)
            return
        if url.path == "/api/session":
            session = self.session()
            data = {"authenticated": session is not None}
            if session is not None:
                data["csrf_token"] = session.csrf_token
                if self.server.demo_release:
                    data["demo_release_draft"] = self.server.demo_release[0]
            self.respond(data)
            return
        if url.path in READ_ROUTES:
            if self.session() is None:
                self.respond({"error": "Owner login required"}, 401)
                return
            self.read_private(url)
            return
        if self.path in STATIC_ROUTES:
            super().do_GET()
        else:
            self.respond({"error": "Not found"}, 404)

    def read_private(self, url):
        try:
            if url.path == "/api/inquiries":
                self.respond(list_inquiries())
            elif url.path == "/api/private-raster":
                query = parse_qs(url.query, max_num_fields=1)
                if set(query) != {"id"} or len(query["id"]) != 1:
                    raise ValueError
                asset = read_private_raster(query["id"][0])
                if asset is None:
                    self.respond({"error": "Private raster not found."}, 404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(asset)))
                self.end_headers()
                self.wfile.write(asset)
            elif url.path == "/api/offline-queue":
                if self.server.offline_queue_path is None:
                    self.respond({"enabled": False})
                else:
                    self.respond({"enabled": True, **read_queue_snapshot(self.server.offline_queue_path)})
            elif url.path == "/api/demo-taxonomy":
                self.demo_taxonomy()
            elif url.path == "/api/demo-enrichment":
                self.demo_enrichment()
            elif url.path == "/api/studio-activity":
                self.respond(recent_activity())
            elif url.path == "/api/studio-overview":
                drafts = list_drafts()
                self.respond({
                    "draft_count": len(drafts),
                    "review_count": sum(get_review(draft["id"])["state"] == "review" for draft in drafts),
                    "latest": [{"title": draft["title"], "revision": draft["revision"]}
                               for draft in drafts[:4]],
                    "sample_sources": self.server.visual_review,
                    "synthetic_intake": self.server.intake_report,
                })
            elif url.path == "/api/preview-index":
                self.respond({"sample_controls": self.server.demo_release is not None,
                              "entries": preview_master_index()})
            elif url.path == "/api/staged-releases":
                synchronized = set(preview_content_index())
                self.respond([{"title": entry.title, "path": entry.canonical_path,
                               "preview_synchronized": entry in synchronized}
                              for entry in staged_content_index()])
            elif url.path == "/api/catalog-items":
                query = parse_qs(url.query, max_num_fields=2)
                if ("kind" not in query or set(query) - {"kind", "after"}
                        or any(len(values) != 1 for values in query.values())):
                    raise ValueError
                self.respond(list_catalog(query["kind"][0], after=query.get("after", [""])[0]))
            elif url.path == "/api/catalog":
                query = parse_qs(url.query, max_num_fields=2)
                if set(query) != {"kind", "key"} or any(len(values) != 1 for values in query.values()):
                    raise ValueError
                self.respond(catalog_history(query["kind"][0], query["key"][0]))
            elif url.path == "/api/settings":
                self.respond(get_settings())
            elif url.path == "/api/settings-history":
                self.respond(settings_history())
            elif url.path == "/api/review-queue":
                queue = []
                for draft in list_drafts():
                    record = get_review(draft["id"])
                    if record["state"] in ("review", "approved"):
                        queue.append({**draft, "review_state": record["state"]})
                self.respond(queue)
            elif url.path == "/api/drafts":
                self.respond(list_drafts())
            else:
                draft_id = int(parse_qs(url.query, max_num_fields=8).get("id", ["1"])[0])
                if draft_id <= 0:
                    raise ValueError
                draft = get_draft(draft_id)
                if draft is None:
                    self.respond({"error": "Article not found"}, 404)
                elif url.path == "/api/draft":
                    self.respond(draft)
                elif url.path == "/api/review":
                    self.respond(get_review(draft_id))
                else:
                    self.respond(get_revisions(draft_id))
        except ValueError:
            self.respond({"error": "Invalid article ID"}, 400)
        except Exception:
            self.respond({"error": "Storage operation failed"}, 500)

    def do_POST(self):
        if not self.valid_boundary(mutation=True):
            self.respond({"error": "Request rejected"}, 403)
            return
        if self.path == "/api/login":
            self.login()
            return
        local_actions = {"/api/demo-release": self.server.demo_release,
                         "/api/demo-index": self.server.demo_release,
                         "/api/demo-taxonomy": self.server.demo_taxonomy,
                         "/api/demo-enrichment": self.server.demo_enrichment}
        if self.path not in WRITE_ROUTES | {"/api/logout"} and not local_actions.get(self.path):
            self.respond({"error": "Not found"}, 404)
            return

        session = self.session()
        if session is None:
            self.respond({"error": "Owner login required"}, 401)
            return
        csrf_values = self.headers.get_all("X-DBB-CSRF", [])
        if (len(csrf_values) != 1 or not csrf_values[0].isascii()
                or not compare_digest(csrf_values[0], session.csrf_token)):
            self.respond({"error": "Request rejected"}, 403)
            return

        try:
            data = self.json_body()
        except OverflowError:
            self.respond({"error": "Request too large"}, 413)
            return
        except (ValueError, TimeoutError, RecursionError):
            self.respond({"error": "Invalid request"}, 400)
            return

        if self.path == "/api/logout":
            self.server.owner_auth.logout(self.token())
            self.respond({"authenticated": False}, cookie=session_cookie())
            return
        if self.path == "/api/demo-taxonomy":
            self.demo_taxonomy(data)
            return
        if self.path == "/api/demo-enrichment":
            try:
                self.demo_enrichment(data)
            except (OSError, KeyError, sqlite3.Error):
                self.respond({"error": "Sample relationship review unavailable."}, 503)
            return
        if self.path == "/api/demo-index":
            self.sync_demo_index(data)
            return
        if self.path == "/api/demo-release":
            self.stage_demo_release(data)
            return
        self.write_private(data)

    def demo_taxonomy(self, decision=None):
        if not self.server.demo_taxonomy:
            self.respond({"error": "Sample taxonomy review is unavailable."}, 404)
            return
        path, identifier = self.server.demo_taxonomy
        try:
            with SyntheticOperationsRegistry(path, supported_mime_types={"text/plain"}, clock=time) as registry:
                if decision is not None:
                    if set(decision) != {"count", "outcome"}:
                        raise ValueError("invalid_review")
                    review_taxonomy_proposal(registry, identifier, decision["outcome"], expected_count=decision["count"])
                self.respond(read_taxonomy_proposal(registry, identifier))
        except (ValueError, KeyError, PermissionError):
            self.respond({"error": "Current proposal could not be reviewed."}, 409)
        except (OSError, sqlite3.Error):
            self.respond({"error": "Private proposal storage unavailable."}, 503)

    def demo_enrichment(self, decision=None):
        if not self.server.demo_enrichment:
            self.respond({"error": "Sample enrichment is unavailable."}, 404)
            return
        path, identifiers = self.server.demo_enrichment
        with SyntheticOperationsRegistry(path, supported_mime_types={"text/plain"}, clock=time) as registry:
            if decision is not None:
                if (set(decision) != {"id", "count", "status"} or decision["id"] not in identifiers
                        or decision["status"] not in ("verified", "rejected") or type(decision["count"]) is not int):
                    self.respond({"error": "Invalid relationship review."}, 400)
                    return
                relation = registry.relationship(decision["id"])
                if relation.kind != "conflicting_information":
                    self.respond({"error": "Only sample conflict candidates can be reviewed."}, 400)
                    return
                try:
                    registry.review_relationship(
                        relation.id, decision["status"], Evidence("owner_fixture_review", (relation.left, relation.right)),
                        expected_review_count=decision["count"],
                    )
                except ValueError:
                    self.respond({"error": "The relationship review has changed. Reload it."}, 409)
                    return
            choices = [registry.relationship(identifier) for identifier in identifiers]
        self.respond([{"id": item.id, "kind": item.kind, "status": item.status, "count": len(item.reviews)}
                      for item in choices])

    def sync_demo_index(self, data):
        if (set(data) != {"confirmed", "generation", "archived"} or data["confirmed"] is not True
                or type(data["generation"]) is not int or type(data["archived"]) is not bool):
            self.respond({"error": "An explicit sample index action is required."}, 400)
            return
        _, candidate = self.server.demo_release
        try:
            release_id, _ = synchronized_index_target(candidate.canonical_path)
            metadata = IndexMetadata("D01", ("D01-routing-and-switching",), ("routing", "verification"),
                                     seo_title="Sample routing validation", archived=data["archived"])
            action = IndexAction(candidate.canonical_path, release_id, data["generation"],
                                 index_digest(metadata), self.token(), True)
            synchronize_index(
                action, metadata,
                authenticate_owner=lambda token: "synthetic-owner" if self.server.owner_auth.session(token) else None,
            )
            self.respond({"sample_controls": True, "entries": preview_master_index()})
        except (ReleaseRejected, ValueError):
            self.respond({"error": "Synchronize the current approved preview or reload its index."}, 409)
        except (OSError, sqlite3.Error):
            self.respond({"error": "Private index unavailable."}, 503)

    def stage_demo_release(self, data):
        draft_id, candidate = self.server.demo_release
        if (set(data) != {"id", "revision", "confirmed"} or type(data["id"]) is not int
                or data["id"] != draft_id or type(data["revision"]) is not int
                or data["confirmed"] is not True):
            self.respond({"error": "An explicit synthetic fixture action is required."}, 400)
            return
        try:
            action = OwnerAction(draft_id, data["revision"], digest_candidate(candidate), None, self.token(), True)
            stage_owner_release(
                action, candidate, synchronize_preview=True,
                authenticate_owner=lambda token: "synthetic-owner" if self.server.owner_auth.session(token) else None,
            )
        except (ReleaseRejected, ValueError):
            self.respond({"error": "The sample needs its exact reviewed text and a current approval."}, 409)
        except (OSError, sqlite3.Error):
            self.respond({"error": "Private preview storage unavailable."}, 503)
        else:
            self.respond({"status": "staged_preview"})

    def login(self):
        try:
            data = self.json_body(limit=1024)
            result = self.server.owner_auth.login(data.get("owner_secret"), self.token())
        except LoginThrottled:
            self.respond({"error": "Try again later"}, 429)
            return
        except OverflowError:
            self.respond({"error": "Request too large"}, 413)
            return
        except (ValueError, TimeoutError, RecursionError):
            self.respond({"error": "Invalid request"}, 400)
            return
        if result is None:
            self.respond({"error": "Owner login failed"}, 401)
            return
        token, session = result
        data = {"authenticated": True, "csrf_token": session.csrf_token}
        if self.server.demo_release:
            data["demo_release_draft"] = self.server.demo_release[0]
        self.respond(data, cookie=session_cookie(token))

    def write_private(self, data):
        try:
            if self.path == "/api/inquiries":
                if not self.server.visual_review or set(data) != {"id", "revision", "status"}:
                    raise ValueError("private_fixture_required")
                update_inquiry(data["id"], data["revision"], data["status"])
                self.respond(list_inquiries())
            elif self.path == "/api/catalog-media":
                self.respond(import_synthetic_raster(data["base64"], synthetic=data["synthetic"]), 201)
            elif self.path == "/api/catalog":
                self.respond(save_catalog(data["kind"], data["key"], data["payload"], data["revision"]))
            elif self.path == "/api/settings":
                self.respond(save_settings(data["configuration"], data["revision"]))
            elif self.path == "/api/review":
                if type(data.get("id")) is not int or type(data.get("revision")) is not int:
                    raise ValueError
                self.respond(transition(data["id"], data["revision"], data["action"]))
            elif self.path == "/api/drafts":
                self.respond(create_draft(data["title"], data["content"]), 201)
            else:
                if type(data.get("id", 1)) is not int or type(data.get("revision")) is not int:
                    raise ValueError
                self.respond(save_draft(data["title"], data["content"], data["revision"],
                                        draft_id=data.get("id", 1)))
        except (ValueError, KeyError, TypeError):
            self.respond({"error": "Invalid or stale draft. Check content and reload."}, 400)
        except Exception:
            self.respond({"error": "Storage operation failed"}, 500)


def make_server(owner_auth, directory, *, address=(LOOPBACK, PORT), visual_review=False, intake_report=None, demo_release=None, demo_enrichment=None, offline_queue_path=None, demo_taxonomy=None):
    if address[0] != LOOPBACK:
        raise ValueError("editor_must_bind_loopback")
    server = ThreadingHTTPServer(address, partial(Handler, directory=directory))
    server.owner_auth = owner_auth
    server.visual_review = visual_review is True
    server.intake_report = intake_report if server.visual_review else None
    server.demo_release = demo_release if server.visual_review else None
    server.demo_enrichment = demo_enrichment if server.visual_review else None
    server.offline_queue_path = offline_queue_path if server.visual_review else None
    server.demo_taxonomy = demo_taxonomy if server.visual_review else None
    server.authority = f"{LOOPBACK}:{server.server_address[1]}"
    server.origin = f"http://{server.authority}"
    return server


def main():
    try:
        owner_auth = OwnerAuth(os.environ.pop(SECRET_ENV, None))
    except ValueError:
        raise SystemExit(f"Set {SECRET_ENV} to a generated owner secret before starting the local studio.") from None
    initialize()
    initialize_review()
    initialize_settings()

    with TemporaryDirectory() as directory:
        for name in ("index.html", "editor.css", "editor.js", "catalog.html", "catalog.js"):
            copyfile(ROOT / name, Path(directory) / name)

        with make_server(owner_auth, directory) as server:
            print("Editorial Studio:", server.origin, flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
