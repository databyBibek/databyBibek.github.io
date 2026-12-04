# Google owner sign-in preparation

The local studio continues to use its existing owner authentication. This optional
contract prepares an HTTPS-only hosted owner interface. Tests use a fake provider
and synthetic identities. No HTTP route, live Google adapter or credentials are
included.

## HTTP integration contract

1. Start with a same-origin POST. Verify the exact configured HTTPS Origin and
   apply an ingress rate limit. Call `begin` and set the returned short-lived
   browser binding cookie before navigating to Google's fixed authorization URL.
   Use the same configured internal callback for every request. Permit only
   `openid email` and use the generated S256 code challenge and nonce.
2. Accept a top-level GET on the fixed callback. Require a single code and state.
   Reject duplicate parameters, OAuth errors and missing browser proof. Clear the
   pending cookie on terminal success or failure. Use `Cache-Control: no-store`
   and `Referrer-Policy: no-referrer`, exclude the callback query from proxy and
   application logs, and serve the callback without third-party resources.
3. Set the returned host-only Secure and HttpOnly session cookie on success.
   Direct the browser to the fixed internal studio entry point. Strict SameSite
   can suppress the cookie during the cross-site navigation chain. Obtain the
   session and its CSRF token through a subsequent same-origin request with
   caching disabled. Exclude CSRF tokens and session cookies from logs and URLs.
4. Require the authenticated cookie for private requests. Require the exact
   HTTPS Origin and session-bound CSRF token for mutations and logout. Clear the
   browser cookie on logout. Keep sensitive responses out of shared caches.
   Apply output encoding and a restrictive Content Security Policy alongside
   session protection.

## Production prerequisites

A separately reviewed provider must pin the Google HTTPS exchange and key
endpoints, validate TLS and timeouts, verify the ID token signature against
trusted rotating Google keys and restrict accepted signing algorithms. It must
reject unsigned or unverifiable claims and return only the verified identity
fields to this module. Discard Google access and refresh tokens. Keep client
credentials in approved private configuration. Confirm the owner's stable
Google subject during authorized enrollment and register the exact HTTPS
callback with the approved Google OAuth client.

The in-process pending and session stores serve one worker and lose state on
restart. Before using multiple workers, provide an authenticated private
shared store with bounded expiry, atomic single-use state and rotation, and
revocation across all workers. Configure the public origin independently of
request headers and review trusted proxy headers and ingress rules. Validate
browser cookie behavior over HTTPS in an approved staging environment,
including redirects, denial, expiration, logout and restart behavior.

Owner sign-in grants access to the studio. Google Drive ingestion retains its
separate Workload Identity Federation identity and read-only authorization.
Publication continues to require independent approval and publication QA.
Activation requires approval for the OAuth client, owner enrollment and
hosting controls.
