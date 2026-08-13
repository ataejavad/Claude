# Architecture Decision Records

An ADR records a decision that was expensive to make and would be expensive to
reverse — so that the next person can see *why*, and can tell a deliberate
choice from an accident.

Write one when the decision constrains future work: a technology choice, a
boundary, a protocol, a trade-off with a real cost on the losing side. Do not
write one for a naming convention or a refactor.

## Format

```markdown
# NNNN — Short title in the imperative

**Status:** Proposed | Accepted | Superseded by ADR-NNNN
**Date:** YYYY-MM-DD

## Context
What forces are at play? What makes this decision necessary now?

## Decision
What was decided, stated plainly.

## Consequences
What becomes easier, what becomes harder, and what we accept as the cost.
```

An ADR is never edited once accepted — supersede it with a new one and link
both ways. The history is the point.

## Index

| # | Title | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-modular-monolith-first.md) | Start as a modular monolith | Accepted |
| [0003](0003-python-fastapi-postgresql.md) | Build on Python, FastAPI and PostgreSQL | Accepted |
| [0004](0004-in-process-event-bus.md) | Ship an in-process event bus behind a contract | Accepted |
| [0005](0005-multi-tenancy-at-the-data-model.md) | Design for multi-tenancy at the data model, not the feature set | Accepted |
| [0006](0006-publish-events-after-commit.md) | Publish domain events after the transaction commits | Accepted |
| [0007](0007-stateless-access-tokens-with-revocable-refresh.md) | Stateless access tokens, revocable refresh tokens | Accepted |
| [0008](0008-in-process-websocket-fan-out.md) | Real-time delivery via an in-process WebSocket connection manager | Superseded by 0009 |
| [0009](0009-replace-messaging-with-self-hosted-matrix.md) | Replace custom messaging with a self-hosted Matrix homeserver | Accepted |
