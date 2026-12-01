"""Unwired Google OIDC authorization contract for one pre-approved owner."""

from base64 import urlsafe_b64encode
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
import re
from secrets import token_urlsafe
from threading import Lock
from time import monotonic, time
from typing import Protocol
from urllib.parse import urlencode, urlsplit


GOOGLE_AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
CALLBACK_PATH = "/api/oidc/callback"
PENDING_COOKIE = "__Host-dbb_editor_oidc"
SESSION_COOKIE = "__Host-dbb_editor_owner"
PENDING_SECONDS = 300
SESSION_SECONDS = 1800
MAX_PENDING = 64
MAX_SESSIONS = 8
CLOCK_SKEW = 60

_OPAQUE = re.compile(r"[a-zA-Z0-9_-]{43}\Z")
_CLIENT_ID = re.compile(r"[a-zA-Z0-9-]{1,160}\.apps\.googleusercontent\.com\Z")
_SUBJECT = re.compile(r"[a-zA-Z0-9._:-]{1,255}\Z")
_DNS_NAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")
_AUTHORIZATION_CODE = re.compile(r"[!-~]{1,4096}\Z")


class OwnerLoginDenied(ValueError):
    """Generic authentication denial without provider or credential details."""


@dataclass(frozen=True)
class GoogleOwnerConfig:
    client_id: str
    owner_subject: str = field(repr=False)
    origin: str
    owner_email: str | None = field(default=None, repr=False)

    def __post_init__(self):
        if type(self.client_id) is not str or not _CLIENT_ID.fullmatch(self.client_id):
            raise ValueError("invalid_editorial_oauth_config")
        if type(self.owner_subject) is not str or not _SUBJECT.fullmatch(self.owner_subject):
            raise ValueError("invalid_editorial_oauth_config")
        if type(self.origin) is not str:
            raise ValueError("invalid_editorial_oauth_config")
        try:
            origin = urlsplit(self.origin)
        except ValueError:
            raise ValueError("invalid_editorial_oauth_config") from None
        if (origin.scheme != "https" or not _DNS_NAME.fullmatch(origin.netloc)
                or self.origin != f"https://{origin.netloc}"):
            raise ValueError("invalid_editorial_oauth_config")
        if self.owner_email is not None and (
            type(self.owner_email) is not str or not 1 <= len(self.owner_email) <= 254
            or not self.owner_email.isascii()
            or not re.fullmatch(r"[^@\s\x00-\x1f\x7f]+@[a-zA-Z0-9.-]+", self.owner_email)
        ):
            raise ValueError("invalid_editorial_oauth_config")

    @property
    def redirect_uri(self):
        return self.origin + CALLBACK_PATH


@dataclass(frozen=True)
class VerifiedGoogleIdentity:
    """An authenticated claim set. Adapters must verify its signature before returning it."""

    issuer: str
    audience: tuple[str, ...]
    subject: str = field(repr=False)
    nonce: str = field(repr=False)
    issued_at: int
    expires_at: int
    email: str = field(repr=False)
    email_verified: bool
    authorized_party: str | None = None


class VerifiedGoogleProvider(Protocol):
    def exchange_verified(self, *, code: str, verifier: str, redirect_uri: str,
                          client_id: str) -> VerifiedGoogleIdentity:
        """Exchange against Google's fixed token endpoint and verify the signed ID token.

        Implementations must enforce the token endpoint and issuer key trust, TLS,
        redirect URI, exchange timeout, and code-verifier policy. Return only
        verified claims. No credentials, access tokens, or refresh tokens escape.
        """


@dataclass(frozen=True)
class LoginStart:
    authorization_url: str = field(repr=False)
    browser_cookie: str = field(repr=False)


@dataclass(frozen=True)
class OwnerSession:
    csrf_token: str = field(repr=False)
    expires_at: float


@dataclass(frozen=True)
class LoginResult:
    session: OwnerSession
    session_cookie: str = field(repr=False)
    clear_browser_cookie: str = field(repr=False)


@dataclass(frozen=True)
class _Pending:
    browser_binding_digest: bytes = field(repr=False)
    verifier: str = field(repr=False)
    nonce: str = field(repr=False)
    started_at: int
    expires_at: float
    previous_session_digest: bytes | None = field(repr=False)


def _digest(value):
    return sha256(value.encode("ascii")).digest()


def _opaque(value):
    return type(value) is str and bool(_OPAQUE.fullmatch(value))


def _cookie(name, value, age, same_site):
    return f"{name}={value}; Path=/; Max-Age={age}; Secure; HttpOnly; SameSite={same_site}"


def clear_pending_cookie():
    return _cookie(PENDING_COOKIE, "", 0, "Lax")


def clear_session_cookie():
    return _cookie(SESSION_COOKIE, "", 0, "Strict")


class GoogleOwnerOAuth:
    """Single-process, server-side login state and sessions. No provider is enabled here."""

    def __init__(self, config: GoogleOwnerConfig, provider: VerifiedGoogleProvider,
                 *, clock=monotonic, wall_clock=time):
        self._config = config
        self._provider = provider
        self._clock = clock
        self._wall_clock = wall_clock
        self._pending = {}
        self._sessions = {}
        self._lock = Lock()

    @staticmethod
    def _prune(entries, now):
        for key, entry in tuple(entries.items()):
            if entry.expires_at <= now:
                del entries[key]

    def begin(self, origin, previous_session=None):
        """Start from a checked same-origin user action. No caller-selected redirect."""
        if origin != self._config.origin:
            raise OwnerLoginDenied("owner_login_denied")
        state, browser_binding, nonce, verifier = (token_urlsafe(32) for _ in range(4))
        challenge = urlsafe_b64encode(_digest(verifier)).rstrip(b"=").decode("ascii")
        with self._lock:
            now = self._clock()
            self._prune(self._pending, now)
            self._prune(self._sessions, now)
            if len(self._pending) >= MAX_PENDING:
                raise OwnerLoginDenied("owner_login_denied")
            previous = _digest(previous_session) if _opaque(previous_session) else None
            self._pending[_digest(state)] = _Pending(
                _digest(browser_binding), verifier, nonce, int(self._wall_clock()),
                now + PENDING_SECONDS, previous if previous in self._sessions else None,
            )
        params = urlencode({
            "client_id": self._config.client_id,
            "redirect_uri": self._config.redirect_uri,
            "response_type": "code",
            "scope": "openid email",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        })
        return LoginStart(
            f"{GOOGLE_AUTHORIZATION_ENDPOINT}?{params}",
            _cookie(PENDING_COOKIE, browser_binding, PENDING_SECONDS, "Lax"),
        )

    def finish(self, *, state, browser_binding, code):
        """Consume one browser-bound callback before exchanging its code."""
        if (not _opaque(state) or not _opaque(browser_binding)
                or type(code) is not str or not _AUTHORIZATION_CODE.fullmatch(code)):
            raise OwnerLoginDenied("owner_login_denied")
        key = _digest(state)
        with self._lock:
            self._prune(self._pending, self._clock())
            pending = self._pending.get(key)
            if pending is None or not compare_digest(pending.browser_binding_digest, _digest(browser_binding)):
                raise OwnerLoginDenied("owner_login_denied")
            del self._pending[key]
        try:
            claims = self._provider.exchange_verified(
                code=code, verifier=pending.verifier, redirect_uri=self._config.redirect_uri,
                client_id=self._config.client_id,
            )
        except Exception:
            raise OwnerLoginDenied("owner_login_denied") from None

        with self._lock:
            now = self._clock()
            wall_now = int(self._wall_clock())
            if now >= pending.expires_at or not self._valid_claims(claims, pending, wall_now):
                raise OwnerLoginDenied("owner_login_denied")
            self._prune(self._sessions, now)
            self._sessions.pop(pending.previous_session_digest, None)
            if len(self._sessions) >= MAX_SESSIONS:
                del self._sessions[next(iter(self._sessions))]
            token = token_urlsafe(32)
            lifetime = min(SESSION_SECONDS, claims.expires_at - wall_now)
            session = OwnerSession(token_urlsafe(32), now + lifetime)
            self._sessions[_digest(token)] = session
        return LoginResult(session, _cookie(SESSION_COOKIE, token, lifetime, "Strict"), clear_pending_cookie())

    def _valid_claims(self, claims, pending, now):
        return (
            type(claims) is VerifiedGoogleIdentity
            and claims.issuer in GOOGLE_ISSUERS
            and claims.audience == (self._config.client_id,)
            and claims.authorized_party in (None, self._config.client_id)
            and claims.subject == self._config.owner_subject
            and _opaque(claims.nonce)
            and compare_digest(claims.nonce, pending.nonce)
            and claims.email_verified is True
            and type(claims.email) is str and bool(claims.email)
            and (self._config.owner_email is None or claims.email == self._config.owner_email)
            and type(claims.issued_at) is int and type(claims.expires_at) is int
            and pending.started_at - CLOCK_SKEW <= claims.issued_at <= now + CLOCK_SKEW
            and now < claims.expires_at
            and 0 < claims.expires_at - claims.issued_at <= 3600 + CLOCK_SKEW
        )

    def session(self, token):
        if not _opaque(token):
            return None
        with self._lock:
            self._prune(self._sessions, self._clock())
            return self._sessions.get(_digest(token))

    def mutation_session(self, token, *, origin, csrf_token):
        """Protect a write using a session plus exact Origin and CSRF token."""
        if origin != self._config.origin or not _opaque(csrf_token):
            return None
        session = self.session(token)
        if session is None or not compare_digest(session.csrf_token, csrf_token):
            return None
        return session

    def logout(self, token, *, origin, csrf_token):
        if self.mutation_session(token, origin=origin, csrf_token=csrf_token) is None:
            raise OwnerLoginDenied("owner_login_denied")
        with self._lock:
            self._sessions.pop(_digest(token), None)
        return clear_session_cookie()
