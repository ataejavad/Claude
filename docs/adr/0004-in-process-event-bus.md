# 0004 — Ship an in-process event bus behind a contract

**Status:** Accepted
**Date:** 2026-08-13

## Context

The platform is event-driven by design: services decouple through events,
workflows trigger on them, audit derives from them, AI reactions hang off them.
The obvious implementation is a message broker — Kafka or RabbitMQ.

But a broker's value is delivering messages *between processes that cannot call
each other*. With a single deployable (ADR-0002), there is no such gap. What a
broker would add on day one is a cluster to run, a partitioning and consumer-
group model to reason about, a second failure domain, and a serialisation format
to version — in exchange for decoupling two modules that share an address space.

The real risk is the opposite one: writing publishers and handlers that assume
in-process semantics, so that adopting a broker later means rewriting every
one of them.

## Decision

Define `EventBus` as a contract in the kernel and ship `InProcessEventBus` as
the only implementation.

The contract establishes the properties handlers must be written against, chosen
so that in-process code is already broker-safe:

- **Handlers are isolated.** One failing handler neither stops the others nor
  fails the publisher.
- **Handlers must be idempotent.** The contract states that an event may be
  delivered more than once. The in-process bus delivers at most once; a
  broker-backed bus will deliver at least once. Code written to the stricter
  requirement survives the switch.
- **Routing is by topic** (`name.vN`), never by producer class, so a producer
  can be replaced without touching consumers.
- **Events carry provenance** — correlation id, causation id, actor, tenant —
  captured from the ambient context, which is exactly what a distributed bus
  will need to propagate.

## Consequences

**Easier.** No broker to operate. Handlers run in the same transaction context
as their trigger, and a failure is one stack trace rather than a correlation
exercise across two logs.

**Harder.** Delivery is not durable: a crash between the database commit and the
handler call loses the notification. This is acceptable while the journal
(ADR-0006) records that the event occurred, and it is the specific reason a
broker-backed implementation will need a transactional outbox rather than a
direct publish at the same call site.

**What we accept.** No cross-process fan-out and no replay until a broker is
adopted. When one is, the change is a new class implementing `EventBus`, an
outbox table, and one line in `bootstrap.py` — no publisher and no handler
changes.
