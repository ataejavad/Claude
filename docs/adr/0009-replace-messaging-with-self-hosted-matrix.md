# 0009 — Replace custom messaging with a self-hosted Matrix homeserver

**Status:** Accepted
**Date:** 2026-08-13

## Context

ADR-0008 accepted a real, explicit limitation: real-time delivery only
reaches clients connected to the same process, and nothing beyond plain
text messages exists. The platform now also needs voice and video calling
between users. Building persistence, multi-device sync, typing indicators,
read receipts, push rules, and WebRTC signaling from scratch is large,
well-trodden ground that a mature, self-hostable, open protocol already
covers — and the platform favors ready-made services over custom builds
when one genuinely fits.

## Decision

Replace the GOS-owned `Conversation`/`Message` domain, its Postgres tables,
the custom WebSocket fan-out, and the REST message-history endpoints
entirely with a self-hosted Matrix homeserver (Synapse), added to
`docker-compose.yml` alongside its own dedicated Postgres (`matrix-postgres`
— Synapse requires `C` collation and owns its schema independently of
Alembic) and a `coturn` TURN server.

The `messaging` module keeps its name and its slot in
`bootstrap.default_modules()` — it is still the platform's messaging
capability, just Matrix-backed now. Its internals shrink to one
responsibility: bridging a GOS-authenticated actor into a Matrix session.
`POST /messaging/session` provisions a shadow Matrix account, its localpart
deterministically derived from the GOS user's UUID
(`domain/matrix_identity.py`), via Synapse's admin shared-secret
registration API, and mints a fresh access token via Synapse's admin
"login as user" API — no Matrix password ever exists for a GOS user to
know, since GOS remains the real identity provider. The one-time
server-admin account that API call authenticates as is created by a
committed helper script, `infra/matrix/bootstrap-admin.sh`, run once per
environment (a chicken-and-egg problem no code path can solve on its own).

Every other capability — rooms, timelines, sending messages, typing,
presence, and voice/video calls — happens directly between the browser
(`matrix-js-sdk`) and Synapse, with no further GOS backend involvement.
Voice/video calling uses Matrix's built-in call signaling with TURN
credentials Synapse hands out automatically via
`/_matrix/client/v3/voip/turnServer` (`turn_uris`/`turn_shared_secret` in
`homeserver.yaml`, matched to coturn's shared secret) — no custom
signaling or credential-minting code.

## Consequences

**Easier.** Full-featured, spec-compliant chat (multi-device, history
sync, typing indicators, read receipts) and voice/video calling, for free,
maintained by the Matrix ecosystem rather than hand-built. The messaging
module shrinks to a small identity-bridging use case with no database of
its own — `ProvisionMatrixSession` needs no unit of work, no repository,
and its tests need no database fixture at all. Real-time delivery is no
longer single-process — Synapse's own sync mechanism replaces
`ConnectionManager` entirely, which is what supersedes ADR-0008 rather
than merely extending it.

**Harder.** A second stateful service — Synapse, its own Postgres, and
coturn — to run, patch, back up and monitor. GOS's application-level
authorization (`get_current_actor`, tenant isolation) does not extend into
Matrix's own room-membership model. Debugging now spans two systems' logs
instead of one. Synapse's admin "login as user" API, verified directly
against a running instance while building this, does not actually bind a
device to the token it mints — neither the login response nor a
subsequent `whoami` reports one — so `device_id` in `MatrixSession` is
generated client-side rather than assigned by Synapse; it labels this
device locally for `matrix-js-sdk` and is not expected to matter until
cross-signing/E2EE key management is built, which this decision does not
attempt.

**What we accept.** Synapse has no native concept of GOS tenants — a
Matrix user id, once known, could be room-invited by anyone on the same
homeserver regardless of GOS tenant. Mitigated, not eliminated: the Matrix
localpart (`gos_<user_uuid_hex>`) is derived from the GOS user's UUID
rather than anything guessable like email; the frontend only ever
resolves counterparties through GOS's own tenant-scoped
`/identity/users`, never a Matrix directory search; Synapse's public user
directory and federation are disabled entirely
(`user_directory.enabled: false`, `federation_domain_whitelist: []`) — a
closed, single-deployment homeserver. A user whose UUID leaked through
some other channel could still be invited to a room by a stranger on the
same homeserver; accepted, given no GOS API discloses another tenant's
user ids today. Also accepted: messaging now depends on an external HTTP
service for a capability that used to be fully in-process —
`POST /messaging/session` fails loudly and specifically
(`MatrixProvisioningError`, mapped to 502) when Synapse is unreachable
rather than degrading anything else (Standard 32), but messaging itself is
simply unavailable when Synapse is down, a real regression from "it's
just our own Postgres."

See also [ADR-0008](0008-in-process-websocket-fan-out.md) (superseded by
this decision).
