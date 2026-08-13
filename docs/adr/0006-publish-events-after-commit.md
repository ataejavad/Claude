# 0006 — Publish domain events after the transaction commits

**Status:** Accepted
**Date:** 2026-08-13

## Context

A domain operation changes state and announces that it changed. The question is
when the announcement happens relative to the database commit, and there are
only bad-in-different-ways answers.

**Publish inside the transaction.** A handler can then observe a change that the
database subsequently refuses. A welcome email goes out for a user who was never
created; a downstream projection records an order that rolled back. The
inconsistency is invisible and permanent.

**Publish from the aggregate, as it mutates.** Same problem, plus the domain
layer now holds a reference to the event bus — infrastructure inside the layer
that is supposed to be free of it.

**Publish after the commit.** A crash in the gap between commit and publish
loses the notification. State is correct; someone was not told.

The third failure is recoverable and the first two are not: a lost notification
can be replayed from a journal, whereas a reaction to a phantom change cannot be
un-reacted to.

## Decision

Aggregates **record** events; they never publish them.

- `AggregateRoot.record_event()` appends to a pending list. The domain layer
  depends on nothing.
- The unit of work tracks the aggregates a use case touched.
- `UnitOfWork.commit()` commits the transaction, and only then drains the
  recorded events onto the bus.
- Leaving the unit-of-work block without committing rolls back *and* discards
  the pending events, so a use case that raises part-way through announces
  nothing.

## Consequences

**Easier.** No subscriber can observe a change that did not land. The domain
layer stays testable with no bus and no database. A use case reads as one
transaction, and the event handling is not interleaved into it.

**Harder.** Handlers run outside the originating transaction, so a handler that
needs to write does so in its own — which is correct, but means the overall
operation is eventually consistent rather than atomic. Handlers must be written
accordingly.

**What we accept.** A process crash between the commit and the publish loses
in-flight notifications. Mitigated today by the event journal, which records
what happened even when nobody was told; resolved properly by a transactional
outbox when the bus becomes broker-backed (ADR-0004), at which point the write
to the outbox joins the business transaction and this call site changes rather
than every publisher.
