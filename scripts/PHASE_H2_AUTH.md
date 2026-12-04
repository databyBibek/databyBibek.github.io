# H.2 · Local owner authentication

Use this boundary only for the synthetic editorial studio on a trusted workstation. The server binds IPv4 loopback and refuses every other configured address. It has no default credentials, identity provisioning, Drive access, reverse-proxy trust, publication route, or production wiring.

## Bootstrap and session contract

Supply a cryptographically generated URL-safe owner secret in `DBB_EDITOR_OWNER_SECRET` before starting `scripts/editorial_dashboard/serve.py` directly. Choose 32–256 URL-safe characters. Do not commit it, paste it into logs, put it in shell arguments, or reuse a production credential. The server consumes the environment value before initializing storage. It retains a comparison digest. Restart it when replacing the secret or invalidating sessions.

The owner session is a random in-memory token carried by a host-only HTTP-only cookie with Strict SameSite and a 30-minute absolute expiry. Login rotates a presented session. Logout invalidates it and clears the cookie. Session count and repeated failed login attempts are bounded. The cookie lacks the Secure attribute because this prototype uses loopback HTTP. Cookies are scoped to hosts rather than ports, so use a trusted local browser context and keep untrusted loopback services outside it. Do not tunnel or expose this HTTP listener. Remote use needs independently reviewed TLS, authenticated identity and session policy.

| Route | Contract |
|---|---|
| `GET /api/session` | Returns authentication state. An authenticated session also receives its CSRF token. |
| `POST /api/login` | Accepts `{"owner_secret":"…"}` JSON up to 1 KiB from the exact local origin. Returns authentication state and a CSRF token. |
| `POST /api/logout` | Requires session cookie, exact origin, CSRF header, and a JSON object. |
| Private draft, settings, and review reads | Require a valid session and reject mismatched origin and host headers. |
| Private draft, settings, and review writes | Require session, exact origin, `X-DBB-CSRF`, and JSON up to 500,000 bytes.

The editable front end should retrieve session state on load, keep the CSRF token in memory, and hide and discard private content on logout or any authorization failure. The static shell is accessible before login. The browser never needs to read the HTTP-only cookie. There is no public release action in this API. Review status in the private database grants no rights to publish.

## Boundary and limitations

Exact authority and Origin checks reject cross-port origins, alternate loopback names, duplicate headers, and null origins. Fetch Metadata blocks cross-site and same-site cross-origin requests when present. There are no CORS allowances. Ambiguous session cookies, transfer-encoded writes, unsupported media types, duplicate JSON fields, non-UTF-8 JSON, and oversized requests are rejected. Responses are non-cacheable and native HTTP request logging is disabled. The existing CSP continues to restrict scripts, connections, framing, and form navigation. Storage errors return fixed responses. Storage itself remains synthetic and local.

Session holders can perform the existing local private operations. This is a single-owner rehearsal and does not implement MFA, a managed identity provider, credential rotation in production, independent approvers or a production authorization ledger. The local secret is trusted bootstrap material. The boundary cannot protect against a compromised workstation, a malicious browser extension, or a user with access to the process environment or database. Production login, managed credentials, trusted runtime, HTTPS, and separately authenticated publication approval need additional review.

## Verification

Six focused regression tests cover missing and invalid bootstrap, actual loopback HTTP authorization, cross-origin and wrong-host rejection, unauthenticated and invalid-CSRF writes, request body handling, session expiry, token rotation, logout and rate limiting. The fixture database uses an owner-only temporary path. Module imports are supported after the storage consumers use package-compatible imports. The direct script also works independently.
