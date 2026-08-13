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
| Caching | `Cache` | *unbound* |
| Object storage | `ObjectStorage` | *unbound* |
| Secrets | `SecretStore` | *unbound* |

An unbound capability raises `NotImplementedCapabilityError` when resolved,
rather than failing obscurely later.

## The only UI so far

`/docs` — interactive Swagger UI generated from the code, served from assets
vendored in `src/gos/api/static/` rather than a CDN, so it works in air-gapped
and egress-restricted deployments. `/openapi.json` is the machine-readable
contract behind it.

There is no application UI. Principle 6 forbids hard-coded screens, so screens
are generated from metadata — which means the metadata engine (Phase 2) has to
exist before the UI runtime (Phase 3) has anything to render.

## The first module: identity

`src/gos/modules/identity/` is the template every later module follows —
`domain/` → `application/` → `infrastructure/` → `presentation/`, wired by its
own `module.py`, added to `bootstrap.default_modules()`, and never imported by
the kernel. It puts a real, authenticated `Actor` into the request context
(`presentation/dependencies.py::get_current_actor`), replacing the anonymous
one `RequestContextMiddleware` establishes by default — everything downstream
already read the actor from the context, so nothing else had to change.

Authorization stays exactly on the rails Standard 27 sets: `Actor.has_permission`
checks a granted permission set, never a role name — even the seeded "owner"
role has no special-cased bypass, only a role that happens to hold every
permission. Details and the trade-offs behind the token design are in
[ADR-0007](../adr/0007-stateless-access-tokens-with-revocable-refresh.md).

## The second module: messaging

`src/gos/modules/messaging/` reuses identity's `get_current_actor` for
authentication (imported, not reimplemented) exactly like every other module,
but it owns no domain model and no database of its own
([ADR-0009](../adr/0009-replace-messaging-with-self-hosted-matrix.md)).
Its one route, `POST /messaging/session`, bridges an authenticated GOS actor
into a session on a self-hosted Matrix homeserver (Synapse): a shadow Matrix
account is provisioned — localpart deterministically derived from the GOS
user's UUID, never their email — and a fresh access token minted via
Synapse's admin API, both reached through `HttpxMatrixAdminClient`
(Standard 3: every external system through an adapter). Rooms, message
history, typing, presence, and voice/video calls happen directly between the
frontend (`matrix-js-sdk`) and Synapse from there — the GOS backend is not
involved in another single messaging request for the session's lifetime.

An earlier, fully custom implementation — a GOS-owned `Conversation`/
`Message` domain with an in-process WebSocket fan-out — is documented, single-
process limitation and all, in
[ADR-0008](../adr/0008-in-process-websocket-fan-out.md), which ADR-0009
superseded rather than merely extended.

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
- **Full tenant isolation** — rows carry `tenant_id` and every identity query
  is scoped by it, but there is no row-level security or per-tenant
  infrastructure yet (ADR-0005)
- **A separate AI authorization framework** — agents will be routed through the
  same permission checks identity already enforces for everyone else
