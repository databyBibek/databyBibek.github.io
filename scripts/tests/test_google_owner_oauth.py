from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
import base64
from threading import Event
import unittest
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

from editorial_dashboard.google_owner_oauth import (
    CALLBACK_PATH, GOOGLE_AUTHORIZATION_ENDPOINT, MAX_PENDING, PENDING_COOKIE, PENDING_SECONDS,
    SESSION_COOKIE, GoogleOwnerConfig, GoogleOwnerOAuth, OwnerLoginDenied, VerifiedGoogleIdentity,
)


CONFIG = GoogleOwnerConfig(
    "synthetic-client.apps.googleusercontent.com", "synthetic-owner",
    "https://editor.example.org", "owner@example.org",
)
CALLBACK_CODE = "synthetic-code"


def token(cookie):
    return cookie.partition("=")[2].partition(";")[0]


def query(start):
    return {key: value[0] for key, value in parse_qs(urlsplit(start.authorization_url).query).items()}


class GoogleOwnerOAuthTests(unittest.TestCase):
    def setUp(self):
        self.monotonic = 1000
        self.wall = 1600000000
        self.provider = Mock()
        self.flow = GoogleOwnerOAuth(
            CONFIG, self.provider, clock=lambda: self.monotonic, wall_clock=lambda: self.wall,
        )

    def valid_claims(self, start):
        return VerifiedGoogleIdentity(
            "https://accounts.google.com", (CONFIG.client_id,), CONFIG.owner_subject,
            query(start)["nonce"], self.wall, self.wall + 3600, CONFIG.owner_email, True,
        )

    def finish(self, start, *, identity=None, browser_binding=None):
        self.provider.exchange_verified.return_value = identity if identity is not None else self.valid_claims(start)
        return self.flow.finish(
            state=query(start)["state"], browser_binding=browser_binding or token(start.browser_cookie), code=CALLBACK_CODE,
        )

    def test_bound_pkce_flow_and_cookie_policy(self):
        start = self.flow.begin(CONFIG.origin)
        self.assertTrue(start.authorization_url.startswith(GOOGLE_AUTHORIZATION_ENDPOINT + "?"))
        self.assertTrue(start.browser_cookie.startswith(PENDING_COOKIE + "="))
        self.assertIn("Path=/; Max-Age=300; Secure; HttpOnly; SameSite=Lax", start.browser_cookie)
        self.assertNotIn("Domain=", start.browser_cookie)
        self.assertNotIn(token(start.browser_cookie), start.authorization_url)
        parameters = query(start)
        self.assertEqual(parameters["scope"], "openid email")
        self.assertEqual(parameters["response_type"], "code")
        self.assertEqual(parameters["code_challenge_method"], "S256")
        self.assertEqual(parameters["redirect_uri"], CONFIG.origin + CALLBACK_PATH)
        self.assertNotIn("access_type", parameters)
        self.assertNotIn("code_verifier", parameters)

        result = self.finish(start)
        exchange = self.provider.exchange_verified.call_args.kwargs
        challenge = base64.urlsafe_b64encode(sha256(exchange["verifier"].encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(challenge, parameters["code_challenge"])
        self.assertEqual(exchange["redirect_uri"], CONFIG.redirect_uri)
        self.assertEqual(exchange["client_id"], CONFIG.client_id)
        self.assertTrue(result.session_cookie.startswith(SESSION_COOKIE + "="))
        self.assertIn("Path=/; Max-Age=1800; Secure; HttpOnly; SameSite=Strict", result.session_cookie)
        self.assertIn("Max-Age=0", result.clear_browser_cookie)
        self.assertNotIn(result.session.csrf_token, repr(result))
        self.assertNotIn(token(result.session_cookie), repr(result))
        self.assertNotIn(parameters["state"], repr(start))
        self.assertEqual(self.flow.session(token(result.session_cookie)), result.session)

    def test_owner_claim_failures_deny_without_session_reuse(self):
        errors = {
            "issuer": "https://external.invalid",
            "audience": ("other-client.apps.googleusercontent.com",),
            "authorized_party": "other-client.apps.googleusercontent.com",
            "subject": "another-owner",
            "nonce": "Z" * 43,
            "email": "another-owner@example.org",
            "email_verified": False,
            "issued_at": self.wall + 61,
            "expires_at": self.wall,
        }
        for field, value in errors.items():
            with self.subTest(field=field):
                start = self.flow.begin(CONFIG.origin)
                claims = replace(self.valid_claims(start), **{field: value})
                with self.assertRaisesRegex(OwnerLoginDenied, "^owner_login_denied$"):
                    self.finish(start, identity=claims)
                with self.assertRaisesRegex(OwnerLoginDenied, "^owner_login_denied$"):
                    self.finish(start)

    def test_origin_state_browser_and_pending_age_fail_closed(self):
        with self.assertRaises(OwnerLoginDenied):
            self.flow.begin("https://untrusted.example.org")
        start = self.flow.begin(CONFIG.origin)
        with self.assertRaises(OwnerLoginDenied):
            self.finish(start, browser_binding="Z" * 43)
        self.provider.exchange_verified.assert_not_called()
        self.finish(start)
        with self.assertRaises(OwnerLoginDenied):
            self.finish(start)
        second = self.flow.begin(CONFIG.origin)
        self.monotonic += PENDING_SECONDS
        with self.assertRaises(OwnerLoginDenied):
            self.finish(second)
        self.assertEqual(self.provider.exchange_verified.call_count, 1)

    def test_simultaneous_callbacks_consume_pending_state_only_once(self):
        start = self.flow.begin(CONFIG.origin)
        ready = Event()
        proceed = Event()

        def exchange(**kwargs):
            ready.set()
            if not proceed.wait(timeout=3):
                raise RuntimeError("synthetic timeout")
            return self.valid_claims(start)

        self.provider.exchange_verified.side_effect = exchange

        def callback():
            return self.flow.finish(state=query(start)["state"], browser_binding=token(start.browser_cookie),
                                    code=CALLBACK_CODE)

        with ThreadPoolExecutor(max_workers=2) as workers:
            first = workers.submit(callback)
            self.assertTrue(ready.wait(timeout=3))
            try:
                with self.assertRaises(OwnerLoginDenied):
                    workers.submit(callback).result(timeout=3)
            finally:
                proceed.set()
            self.assertIsNotNone(first.result(timeout=3))
        self.assertEqual(self.provider.exchange_verified.call_count, 1)

    def test_session_csrf_rotation_logout_and_short_token_lifetime(self):
        result = self.finish(self.flow.begin(CONFIG.origin))
        original = token(result.session_cookie)
        csrf = result.session.csrf_token
        for origin, submitted in (("https://elsewhere.example.org", csrf), (CONFIG.origin, "Z" * 43)):
            with self.subTest(origin=origin):
                self.assertIsNone(self.flow.mutation_session(original, origin=origin, csrf_token=submitted))
                with self.assertRaises(OwnerLoginDenied):
                    self.flow.logout(original, origin=origin, csrf_token=submitted)
        self.assertEqual(self.flow.mutation_session(original, origin=CONFIG.origin, csrf_token=csrf),
                         result.session)
        rotated = self.finish(self.flow.begin(CONFIG.origin, previous_session=original))
        current = token(rotated.session_cookie)
        self.assertIsNone(self.flow.session(original))
        self.assertNotEqual(result.session.csrf_token, rotated.session.csrf_token)
        cleared = self.flow.logout(current, origin=CONFIG.origin, csrf_token=rotated.session.csrf_token)
        self.assertIn("Max-Age=0", cleared)
        self.assertIsNone(self.flow.session(current))
        start = self.flow.begin(CONFIG.origin)
        short = self.finish(start, identity=replace(self.valid_claims(start), expires_at=self.wall + 5))
        self.assertIn("Max-Age=5", short.session_cookie)
        self.monotonic += 5
        self.assertIsNone(self.flow.session(token(short.session_cookie)))

    def test_provider_failure_and_late_exchange_are_sanitized(self):
        first = self.flow.begin(CONFIG.origin)
        self.provider.exchange_verified.side_effect = RuntimeError("synthetic-confidential-details")
        with self.assertRaisesRegex(OwnerLoginDenied, "^owner_login_denied$"):
            self.finish(first)
        self.provider.exchange_verified.side_effect = None
        with self.assertRaises(OwnerLoginDenied):
            self.finish(first)
        second = self.flow.begin(CONFIG.origin)

        def exchange(**kwargs):
            self.monotonic += PENDING_SECONDS
            return self.valid_claims(second)

        self.provider.exchange_verified.side_effect = exchange
        with self.assertRaises(OwnerLoginDenied):
            self.finish(second)

    def test_pending_capacity_and_expiry(self):
        for _ in range(MAX_PENDING):
            self.flow.begin(CONFIG.origin)
        with self.assertRaises(OwnerLoginDenied):
            self.flow.begin(CONFIG.origin)
        self.monotonic += PENDING_SECONDS
        self.assertIsNotNone(self.flow.begin(CONFIG.origin))

    def test_config_requires_canonical_https_origin_and_client(self):
        for origin in (
            "http://editor.example.org", "https://editor.example.org/", "https://editor.example.org:443",
            "https://user@editor.example.org", "https://editor.example.org/path", "https://127.0.0.1",
        ):
            with self.subTest(origin=origin):
                with self.assertRaisesRegex(ValueError, "invalid_editorial_oauth_config"):
                    replace(CONFIG, origin=origin)
        with self.assertRaises(ValueError):
            replace(CONFIG, client_id="not-a-google-client")
