"""Serve the synthetic portfolio preview privately on the local loopback address."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import copyfile
import signal
from tempfile import TemporaryDirectory

PREVIEW_ROOT = Path(__file__).resolve().parent
REPOSITORY = PREVIEW_ROOT.parents[1]
PREVIEW_FILES = ("index.html", "preview.css", "preview.js")


class PreviewHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; img-src 'self'; style-src 'self'; script-src 'self'; "
            "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args):
        # Request URLs and form details are outside the preview logs.
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)

    with TemporaryDirectory(prefix="dbb-portfolio-preview-") as root:
        location = Path(root)
        for filename in PREVIEW_FILES:
            copyfile(PREVIEW_ROOT / filename, location / filename)
        copyfile(REPOSITORY / "assets" / "images" / "branding" / "logo.svg", location / "logo.svg")
        handler = partial(PreviewHandler, directory=root)
        with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
            print(f"Preview http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
