from http.client import HTTPConnection
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from editorial_dashboard import storage
from editorial_dashboard.owner_auth import (
    COOKIE_NAME, LoginThrottled, MAX_FAILED_LOGINS, OwnerAuth, SESSION_SECONDS, cookie_token,
)
# The base standalone script's storage consumers resolve the same module. This
# alias is test scoped and can disappear when their package imports land.
with patch.dict(sys.modules, {"storage": storage}):
    from editorial_dashboard import serve


SECRET = "synthetic-owner-secret-" + "X" * 32


class SessionTests(unittest.TestCase):
    def test_expiration_rotation_and_revocation(self):
        timestamp = [1]
        auth = OwnerAuth(SECRET, clock=lambda: timestamp[0])
        token, original = auth.login(SECRET)
        rotated, current = auth.login(SECRET, token)
        self.assertIsNone(auth.session(token))
        self.assertNotEqual(original.csrf_token, current.csrf_token)
        self.assertEqual(auth.session(rotated), current)
        timestamp[0] += SESSION_SECONDS
        self.assertIsNone(auth.session(rotated))
        token, _ = auth.login(SECRET)
        auth.logout(token)
        self.assertIsNone(auth.session(token))

    def test_repeated_failures_are_bounded_and_decay(self):
        timestamp = [1]
        auth = OwnerAuth(SECRET, clock=lambda: timestamp[0])
        for _ in range(MAX_FAILED_LOGINS):
            self.assertIsNone(auth.login("incorrect-owner-secret-" + "X" * 32))
        with self.assertRaises(LoginThrottled):
            auth.login(SECRET)
        timestamp[0] += 60
        self.assertIsNotNone(auth.login(SECRET))

    def test_invalid_bootstrap_and_ambiguous_cookie(self):
        for secret in (None, "", "short", "x" * 31, "x" * 257, " " * 40):
            with self.assertRaisesRegex(ValueError, "owner_secret_required"):
                OwnerAuth(secret)
        token, _ = OwnerAuth(SECRET).login(SECRET)
        self.assertEqual(cookie_token([f"{COOKIE_NAME}={token}; harmless=other"]), token)
        self.assertIsNone(cookie_token([f"{COOKIE_NAME}={token}; {COOKIE_NAME}=another"]))
        self.assertIsNone(cookie_token([f"{COOKIE_NAME}={token}", f"{COOKIE_NAME}={token}"]))


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory(prefix="dbb-auth-test-")
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        storage_patch = patch.multiple(storage, ROOT=root / "private", DATABASE=root / "private" / "studio.sqlite3")
        storage_patch.start()
        self.addCleanup(storage_patch.stop)
        serve.initialize()
        serve.initialize_review()
        serve.initialize_settings()
        web = root / "web"
        web.mkdir()
        (web / "index.html").write_text("Synthetic local sign-in page.", encoding="utf-8")
        (web / "private-sentinel").write_text("Synthetic private notes.", encoding="utf-8")
        self.server = serve.make_server(OwnerAuth(SECRET), web, address=("127.0.0.1", 0))
        self.addCleanup(self.server.server_close)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, timeout=2)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, data=None, headers=None):
        supplied = dict(headers or {})
        body = json.dumps(data) if data is not None else None
        if method == "POST":
            supplied.setdefault("Origin", self.server.origin)
            supplied.setdefault("Content-Type", "application/json")
        connection = HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=3)
        try:
            connection.request(method, path, body=body, headers=supplied)
            response = connection.getresponse()
            result = response.read()
            kind = response.getheader("Content-Type", "")
            return response.status, response.headers, json.loads(result) if kind == "application/json" else result
        finally:
            connection.close()

    def login(self):
        status, headers, result = self.request("POST", "/api/login", {"owner_secret": SECRET})
        self.assertEqual(status, 200)
        self.assertTrue(result["authenticated"])
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        self.assertNotIn(SECRET, repr(result))
        return {"Cookie": headers["Set-Cookie"].split(";", 1)[0], "X-DBB-CSRF": result["csrf_token"]}

    def test_private_reads_are_closed_until_login_and_after_logout(self):
        for route in serve.READ_ROUTES:
            status, headers, result = self.request("GET", route)
            self.assertEqual(status, 401, route)
            self.assertNotIn("Cloud Printing", repr(result))
            self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(self.request("GET", "/api/session")[2], {"authenticated": False})
        self.assertEqual(self.request("GET", "/")[0], 200)
        self.assertEqual(self.request("GET", "/private-sentinel")[0], 404)
        owner = self.login()
        status, _, result = self.request("GET", "/api/draft", headers=owner)
        self.assertEqual(status, 200)
        self.assertIn("Cloud Printing", result["title"])
        login_info = self.request("GET", "/api/session", headers=owner)[2]
        self.assertEqual(login_info["csrf_token"], owner["X-DBB-CSRF"])
        self.assertEqual(self.request("POST", "/api/logout", {}, headers=owner)[0], 200)
        self.assertEqual(self.request("GET", "/api/draft", headers=owner)[0], 401)

    def test_mutations_require_the_correct_origin_session_and_csrf(self):
        body = {"title": "Synthetic second draft", "content": "For local regression only."}
        self.assertEqual(self.request("POST", "/api/drafts", body)[0], 401)
        auth = self.login()
        for headers in (
            {**auth, "Host": "other.invalid"},
            {**auth, "Origin": "http://localhost:8767"},
            {**auth, "Origin": "null"},
            {**auth, "Sec-Fetch-Site": "same-site"},
            {"Cookie": auth["Cookie"]},
            {**auth, "X-DBB-CSRF": "not-the-bound-token"},
        ):
            with self.subTest(headers=headers.keys()):
                self.assertEqual(self.request("POST", "/api/drafts", body, headers=headers)[0], 403)
        self.assertEqual(len(serve.list_drafts()), 1)
        self.assertEqual(self.request("POST", "/api/drafts", body, headers=auth)[0], 201)
        self.assertEqual(len(serve.list_drafts()), 2)
        self.assertEqual(self.request("GET", "/api/settings", headers={**auth, "Origin": "https://other.invalid"})[0], 403)
        self.assertEqual(self.request("POST", "/api/publish", {}, headers=auth)[0], 404)
        with self.assertRaisesRegex(ValueError, "editor_must_bind_loopback"):
            serve.make_server(OwnerAuth(SECRET), self.directory.name, address=("0.0.0.0", 0))

    def test_bad_login_and_content_lengths_do_not_reach_storage(self):
        self.assertEqual(self.request("POST", "/api/login", {"owner_secret": SECRET}, {"Origin": "https://other.invalid"})[0], 403)
        self.assertEqual(self.request("POST", "/api/login", {"owner_secret": "wrong"})[0], 401)
        self.assertEqual(self.request("POST", "/api/login", {"owner_secret": "x" * 1100})[0], 413)
        owner = self.login()
        for extra, expected in (({"Content-Length": "500001"}, 413),
                                ({"Content-Type": "text/plain"}, 400),
                                ({"Transfer-Encoding": "chunked"}, 400),
                                ({"Content-Length": "-1"}, 400)):
            self.assertEqual(self.request("POST", "/api/drafts", {"title": "unused"}, {**owner, **extra})[0], expected)
        self.assertEqual(len(serve.list_drafts()), 1)

    def test_demo_release_route_is_isolated_and_requires_owner_csrf_and_review(self):
        from release_validation.gate import Claim, Evidence, ReleaseCandidate

        request = {"id": 1, "revision": 1, "confirmed": True}
        owner = self.login()
        self.assertEqual(self.request("POST", "/api/demo-release", request, headers=owner)[0], 404)
        draft = storage.get_draft()
        body = draft["content"]
        candidate = ReleaseCandidate(
            "synthetic", draft["title"], body, "/blog/sample/",
            (Claim(body, ("source",)),),
            (Evidence("source", body, "https://example.org/synthetic", True, True),),
        )
        self.server.demo_release = (1, candidate)
        self.assertEqual(self.request("POST", "/api/demo-release", request)[0], 401)
        self.assertEqual(self.request("POST", "/api/demo-release", request,
                                      headers={"Cookie": owner["Cookie"]})[0], 403)
        self.assertEqual(self.request("POST", "/api/demo-release", dict(request, confirmed=False),
                                      headers=owner)[0], 400)
        self.assertEqual(self.request("POST", "/api/demo-release", request, headers=owner)[0], 409)
        self.assertEqual(self.request("GET", "/api/staged-releases", headers=owner)[2], [])


if __name__ == "__main__":
    unittest.main()
