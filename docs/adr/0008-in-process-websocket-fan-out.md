# 0008 — Real-time delivery via an in-process WebSocket connection manager

**Status:** Superseded by [ADR-0009](0009-replace-messaging-with-self-hosted-matrix.md)
**Date:** 2026-08-13

## Context

Messaging needs to push new messages to connected clients in real time.
Standard 16 asks services to remain stateless wherever possible, and a
WebSocket connection is the opposite of that — it is a long-lived handle tied
to one specific process, which is exactly the kind of state stateless design
externalises into a database, cache or broker.

The honest options for "who holds the connection" are: hold it in the
process that accepted it (simple, but only reaches clients connected to that
same process), or externalise delivery through a pub/sub layer — Redis
Pub/Sub, or the eventual message broker from ADR-0004 — so any process can
publish and any process's connections receive it. The second is the correct
shape for more than one running instance. It is also a new infrastructure
dependency, adopted before there is a second instance to justify it.

## Decision

`ConnectionManager` (`modules/messaging/infrastructure/realtime.py`) holds
open sockets in process memory, keyed by user id. `MessagePushHandler`
subscribes to `MessageSent` on the kernel `EventBus` exactly like any other
handler — real-time delivery is not a special code path, it is one more
subscriber, and it inherits ADR-0006's guarantee for free: nobody is pushed a
message that a database error then rolled back.

Because delivery is in-process, the WebSocket route
(`presentation/router.py::websocket_endpoint`) is deliberately receive-only
for clients. Every write — sending a message, creating a conversation,
managing membership — goes through the REST endpoints, which are validated,
authenticated and audited the same way as the rest of the API. The socket
exists purely to push what those endpoints already committed, not to carry a
second, parallel command protocol.

This is an explicit, accepted single-process limitation, not an oversight:
two users connected to two different instances of this API cannot reach each
other through it today.

## Consequences

**Easier.** No new infrastructure to run or operate. Push delivery is a plain
Python `dict[user_id, set[socket]]` and an `await socket.send_json(...)` — the
entire mechanism is legible in one file, and it is exercised by an ordinary
`EventBus` subscriber test, not a mock of a broker client.

**Harder.** Running more than one instance of the API silently breaks
real-time delivery for whichever users end up connected to a different
instance than the sender — messages still send and still persist correctly,
they just don't push to that instance's connections. This is a real
limitation, not a performance characteristic, and it must be resolved before
this platform runs behind a load balancer with more than one replica.

**What we accept.** Horizontal scaling of the messaging module's real-time
path does not work today. The fix is not a rewrite: publish `MessageSent`
through a shared layer (Redis Pub/Sub is the smallest step; the eventual
broker from ADR-0004 if one is adopted by then) that every instance's
`ConnectionManager` subscribes to, replacing the direct
`event_bus.subscribe(MessageSent, ...)` in `module.py` with one that also
forwards across instances. `MessagePushHandler` and `ConnectionManager`
themselves would not need to change — only what sits between them.
