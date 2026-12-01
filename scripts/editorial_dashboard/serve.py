"""Local synthetic editorial dashboard."""

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile
from storage import (initialize, get_draft, save_draft,
                     get_revisions, list_drafts, create_draft)
from urllib.parse import urlsplit, parse_qs
from review import initialize_review, get_review, transition
from website_settings import (
    initialize_settings, get_settings,
    save_settings, settings_history
)

ROOT = Path(__file__).resolve().parent
ORIGIN = "http://127.0.0.1:8767"


class Handler(SimpleHTTPRequestHandler):

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; "
            "script-src 'self'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'none'"
        )
        super().end_headers()

    def log_message(self, format, *args):
        pass

    def respond(self, data, status=200):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def valid_host(self):
        return self.headers.get("Host") == "127.0.0.1:8767"

    def do_HEAD(self):
        self.send_error(405)

    def do_GET(self):
        if not self.valid_host():
            self.send_error(403)
            return

        url = urlsplit(self.path)

        if url.path == "/api/settings":
            self.respond(get_settings())
            return

        if url.path == "/api/settings-history":
            self.respond(settings_history())
            return

        if url.path == "/api/review":
            try:
                draft_id = int(
                    parse_qs(url.query).get("id", ["1"])[0]
                )
                self.respond(get_review(draft_id))
            except ValueError:
                self.respond({"error": "Invalid article"}, 400)
            return

        if url.path == "/api/review-queue":
            queue = []
            for draft in list_drafts():
                record = get_review(draft["id"])
                if record["state"] in ("review", "approved"):
                    queue.append({
                        **draft,
                        "review_state": record["state"]
                    })
            self.respond(queue)
            return

        if url.path == "/api/drafts":
            self.respond(list_drafts())
            return

        if url.path in ("/api/draft", "/api/revisions"):
            try:
                draft_id = int(
                    parse_qs(url.query).get("id", ["1"])[0]
                )
                if draft_id <= 0:
                    raise ValueError()
            except ValueError:
                self.respond({"error": "Invalid article ID"}, 400)
                return

            draft = get_draft(draft_id)

            if draft is None:
                self.respond({"error": "Article not found"}, 404)
            elif url.path == "/api/draft":
                self.respond(draft)
            else:
                self.respond(get_revisions(draft_id))

            return

        if self.path in ("/", "/index.html", "/editor.css", "/editor.js"):
            super().do_GET()

        else:
            self.send_error(404)

    def do_POST(self):
        if (
            not self.valid_host()
            or self.headers.get("Origin") != ORIGIN
            or self.headers.get("Content-Type") != "application/json"
        ):
            self.respond({"error": "Request rejected"}, 403)
            return

        if self.path not in ("/api/draft", "/api/drafts", "/api/review", "/api/settings"):
            self.respond({"error": "Not found"}, 404)
            return

        try:
            size = int(self.headers.get("Content-Length", "0"))

            if not 0 < size <= 500000:
                raise ValueError()

            data = json.loads(self.rfile.read(size))

            if not isinstance(data, dict):
                raise ValueError()

            if self.path == "/api/settings":
                self.respond(save_settings(
                    data["configuration"],
                    data["revision"]
                ))
                return

            if self.path == "/api/review":
                if type(data.get("id")) is not int:
                    raise ValueError()
                if type(data.get("revision")) is not int:
                    raise ValueError()

                self.respond(transition(
                    data["id"],
                    data["revision"],
                    data["action"]
                ))
                return

            if self.path == "/api/drafts":
                self.respond(
                    create_draft(data["title"], data["content"]),
                    201
                )
                return

            if type(data.get("id", 1)) is not int:
                raise ValueError()

            if type(data.get("revision")) is not int:
                raise ValueError()

            draft = save_draft(
                data["title"],
                data["content"],
                data["revision"],
                draft_id=data.get("id", 1)
            )

            self.respond(draft)

        except (ValueError, KeyError, TypeError):
            self.respond(
                {"error": "Invalid or stale draft. Check content and reload."},
                400
            )

        except Exception:
            self.respond({"error": "Storage operation failed"}, 500)


if __name__ == "__main__":
    initialize()
    initialize_review()
    initialize_settings()

    with TemporaryDirectory() as directory:
        for name in ("index.html", "editor.css", "editor.js"):
            copyfile(ROOT / name, Path(directory) / name)

        handler = partial(Handler, directory=directory)

        with ThreadingHTTPServer(("127.0.0.1", 8767), handler) as server:
            print("Editorial Studio:", ORIGIN, flush=True)

            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
