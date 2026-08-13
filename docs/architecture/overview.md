# Architecture overview

## What the kernel is

Not an application with features, but a runtime that provides capabilities.
Domain behaviour is defined *on* it — through metadata, modules, adapters and
plugins — rather than compiled *into* it.

The rule the whole design serves:

> Build the kernel once; define and evolve the platform through metadata, APIs,
> events, services and extensions.

## The shape

```
                        ┌─────────────────────────────┐
   HTTP / mobile /      │      api/  (presentation)   │
   external systems ───►│  routing, schemas, problem  │
   automation / agents  │  responses, request context │
                        └──────────────┬──────────────┘
                                       │
                        ┌──────────────▼──────────────┐
                        │   modules/  (application)   │
                        │  use cases, orchestration   │
                        └──────────────┬──────────────┘
                                       │
                        ┌──────────────▼──────────────┐
                        │   kernel/  (domain + core)  │
                        │  entities, events, rules,   │
                        │  contracts, context, errors │
                        └──────────────▲──────────────┘
                                       │ implements
                        ┌──────────────┴──────────────┐
                        │ platform/  (infrastructure) │
                        │  PostgreSQL, Redis, storage,│
                        │  brokers, external clients  │
                        └─────────────────────────────┘
```

Dependencies point inward. `kernel/` imports nothing from the layers around it.
`bootstrap.py` is the only file that knows both a contract and its
implementation.

## How a request flows

```
1. RequestContextMiddleware
       mints a request id, adopts any inbound correlation id, establishes
       the actor and tenant in context variables

2. Route handler
       validates the payload against a Pydantic schema, calls a use case,
       and contains no business logic

3. Use case (application)
       opens a unit of work, loads aggregates through repository interfaces

4. Aggregate (domain)
       enforces the invariant, records what happened as a domain event

5. Unit of work
       commits the transaction …
       … then publishes the recorded events

6. Subscribers
       react — the event journal always, business handlers where registered
```

Steps 1 and 5 are where the platform's guarantees live. Everything logged,
emitted or audited between them inherits its identifiers from step 1 without
anyone passing them along, and nothing outside reacts to a change that step 5
did not commit.

## Where things go

| You are adding… | It belongs in… |
|---|---|
| a business rule | the module's `domain/` |
| an orchestration of rules | the module's `application/` |
| a database query | the module's `infrastructure/` |
| an HTTP endpoint | the module's `presentation/`, exposed via its router |
| a third-party client | `platform/` behind a kernel contract |
| a capability every module needs | `kernel/contracts/`, bound in `bootstrap.py` |
| a new deployable capability | a new `Module` |

## Kernel capabilities

| Capability | Contract | Implementation today |
|---|---|---|
| Configuration | `Settings` | pydantic-settings, env + `.env` |
| Time | `Clock` | `SystemClock` (`FrozenClock` in tests) |
| Events | `EventBus` | `InProcessEventBus` (ADR-0004) |
| Persistence | `UnitOfWork`, `Repository` | SQLAlchemy + PostgreSQL |
| Caching | `Cache` | *unbound — Phase 1* |
| Object storage | `ObjectStorage` | *unbound* |
| Secrets | `SecretStore` | *unbound* |

An unbound capability raises `NotImplementedCapabilityError` when resolved,
rather than failing obscurely later.

## The only UI in Phase 0

`/docs` — interactive Swagger UI generated from the code, served from assets
vendored in `src/gos/api/static/` rather than a CDN, so it works in air-gapped
and egress-restricted deployments. `/openapi.json` is the machine-readable
contract behind it.

There is no application UI. Principle 6 forbids hard-coded screens, so screens
are generated from metadata — which means the metadata engine (Phase 2) has to
exist before the UI runtime (Phase 3) has anything to render.

## Configuration

Read from the environment with the `GOS_` prefix; nested settings use a double
underscore (`GOS_DATABASE__POOL_SIZE`). Validated once at startup and frozen.

Secrets are typed `SecretStr`, so they do not survive a stray `repr()`, and the
logging pipeline redacts credential-shaped keys as a second line of defence.
Neither replaces the rule: no secret in source control, ever.

## Observability

Every log record carries the request id, correlation id, actor and tenant from
the ambient context. Every published event is journalled to `platform_event_log`
with the same provenance, append-only.

Distributed tracing and per-service metrics are deliberately absent: with one
deployable there is nothing to trace *across*, and OpenTelemetry arrives with
the first extracted service.

## What is deliberately not here yet

Each of these is a decision, not an omission:

- **A message broker** — nothing to decouple across a network yet (ADR-0004)
- **Distributed tracing** — one process, one stack trace
- **Tenant isolation** — the column exists; enforcement is Phase 1 (ADR-0005)
- **Authentication** — the actor is anonymous until Phase 1
- **A separate AI authorization framework** — agents will be routed through the
  same permission checks as everyone else, which is why those have to exist
  first
