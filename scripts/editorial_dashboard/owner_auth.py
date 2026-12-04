"""In-memory owner sessions for the trusted, local editorial prototype."""

from collections import deque
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
import re
from secrets import token_urlsafe
from threading import Lock
from time import monotonic


SECRET_ENV = "DBB_EDITOR_OWNER_SECRET"
COOKIE_NAME = "dbb_editor_session"
_SECRET = re.compile(r"[a-zA-Z0-9_-]{32,256}\Z")
_TOKEN = re.compile(r"[a-zA-Z0-9_-]{43}\Z")
SESSION_SECONDS = 30 * 60
MAX_SESSIONS = 8
LOGIN_WINDOW_SECONDS = 60
MAX_FAILED_LOGINS = 6


class LoginThrottled(Exception):
    """Too many failed login attempts in the local owner's login window."""


@dataclass(frozen=True)
class Session:
    csrf_token: str
    expires_at: float


def _digest(value):
    return sha256(value.encode("utf-8")).digest()


def cookie_token(header_values):
    """Reject duplicate session cookies rather than accepting an ambiguous ID."""
    if len(header_values) != 1:
        return None
    matches = []
    for pair in header_values[0].split(";"):
        name, separator, value = pair.strip().partition("=")
        if separator and name == COOKIE_NAME:
            matches.append(value)
    if len(matches) == 1 and _TOKEN.fullmatch(matches[0]):
        return matches[0]
    return None


def session_cookie(token=None):
    value = "" if token is None else token
    max_age = 0 if token is None else SESSION_SECONDS
    return f"{COOKIE_NAME}={value}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Strict"


class OwnerAuth:
    def __init__(self, owner_secret, *, clock=monotonic):
        if type(owner_secret) is not str or not _SECRET.fullmatch(owner_secret):
            raise ValueError("owner_secret_required")
        self._secret = _digest(owner_secret)
        self._clock = clock
        self._sessions = {}
        self._failures = deque()
        self._lock = Lock()

    def _prune(self, now):
        for key, session in tuple(self._sessions.items()):
            if session.expires_at <= now:
                del self._sessions[key]
        while self._failures and self._failures[0] <= now - LOGIN_WINDOW_SECONDS:
            self._failures.popleft()

    def login(self, owner_secret, previous_token=None):
        with self._lock:
            now = self._clock()
            self._prune(now)
            if len(self._failures) >= MAX_FAILED_LOGINS:
                raise LoginThrottled
            valid = type(owner_secret) is str and bool(_SECRET.fullmatch(owner_secret))
            supplied = _digest(owner_secret) if valid else bytes(32)
            if not compare_digest(self._secret, supplied):
                self._failures.append(now)
                return None
            self._failures.clear()
            if previous_token is not None:
                self._sessions.pop(_digest(previous_token), None)
            if len(self._sessions) >= MAX_SESSIONS:
                del self._sessions[next(iter(self._sessions))]
            token = token_urlsafe(32)
            session = Session(token_urlsafe(32), now + SESSION_SECONDS)
            self._sessions[_digest(token)] = session
            return token, session

    def session(self, token):
        with self._lock:
            self._prune(self._clock())
            return self._sessions.get(_digest(token)) if token is not None else None

    def logout(self, token):
        with self._lock:
            self._sessions.pop(_digest(token), None)
