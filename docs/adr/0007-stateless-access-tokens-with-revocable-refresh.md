# 0007 — Stateless access tokens, revocable refresh tokens

**Status:** Accepted
**Date:** 2026-08-13

## Context

Every authenticated request needs the caller's identity and permissions
available cheaply, and the platform needs a way to end a session before its
natural expiry — a logout, a revoked role, a compromised device. A single
token type cannot do both well: a token that is cheap to verify (no database
lookup) cannot also be revocable in real time, and a token that is revocable in
real time is a database lookup on every request.

## Decision

Two tokens, each optimised for what it is actually for.

**Access token** — a signed JWT, verified locally from its signature alone, no
database round trip. It embeds the caller's permissions at issue time. Short
TTL (15 minutes by default): the trade this makes explicit is that a
permission change — a role edited, a role revoked — takes effect on the
user's *next* login or refresh, not immediately. Acceptable given how short
the window is, and far cheaper than a permission lookup on every request.

**Refresh token** — an opaque, high-entropy random string. Only its SHA-256
hash is stored, the same reasoning as a password hash: a database dump must
not hand out live sessions. Verified by lookup, not signature, which is what
makes it revocable in real time — `logout` and a future "sign out everywhere"
both just flip a row. Rotated on every use: the token returned by `/refresh`
immediately invalidates the one that was spent, so a stolen refresh token is
usable exactly once before the legitimate client's next refresh fails loudly —
a concrete signal of theft that a static long-lived refresh token would not
give.

## Consequences

**Easier.** Verifying an access token costs nothing beyond a signature check —
no database, no cache, on the platform's hottest path. Revocation exists and
is real, just scoped to the refresh token rather than the access token.

**Harder.** A revoked role is not enforced until the access token naturally
expires or the user refreshes. Anything that must take effect *immediately* —
disabling a compromised account outright, for instance — cannot rely on
permission changes alone; `User.disable()` is checked at `AuthenticateUser` and
`RefreshAccessToken` time specifically so account disablement, unlike a role
edit, cannot wait out an access token's TTL.

**What we accept.** No cross-device "sign out everywhere" yet — the store has
the shape for it (`revoke` takes a token id), but nothing calls it across every
token for a user. That is one more repository query away when the identity
module's presentation layer needs it, not a redesign.
