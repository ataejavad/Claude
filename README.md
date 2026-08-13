# GOS Platform Kernel

A metadata-driven, API-first, event-driven, AI-native, multi-tenant platform
runtime.

The long-term product is a **Digital Twin and Decision Intelligence platform**:
it unifies a user's or organisation's data, tools, activities, relationships,
resources and goals into one continuously updated model, understands the two-way
relationship between them and their environment, and turns that understanding
into recommendations, decision support, and actionable paths toward their goals.

This repository is the **kernel** that product runs on. The kernel is not the
application. It provides identity, metadata, APIs, events, workflow, audit,
tenancy, configuration, AI access, and dynamic UI generation — and domain
behaviour is defined *on top of it*, through metadata, modules and adapters.

> Build the kernel once; define and evolve the platform through metadata, APIs,
> events, services and extensions.

---

## Status

| Phase | Scope | State |
|---|---|---|
| **0** | Kernel foundation: config, errors, context, logging, DI, events, domain primitives, persistence, HTTP surface | **Done** |
| **1** | Identity, tenancy, authentication, RBAC, audit | **Done** |
| — | Messaging: direct/group conversations, real-time over WebSocket | **Done** *(built ahead of schedule, on top of Phase 1)* |
| 2 | Metadata engine: entity/field/relationship definitions, dynamic records | Next |
| 3 | Metadata-driven UI runtime | Planned |
| 4 | Workflow and rules engine | Planned |
| 5 | Integration adapters and the sandboxed execution layer | Planned |
| 6 | AI provider layer, agents, tool registry | Planned |
| 7 | Digital twin, goals, paths, simulation | Planned |

The full plan is in [`docs/architecture/roadmap.md`](docs/architecture/roadmap.md).

---

## Quick start

```bash
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"

cp .env.example .env          # then edit — never commit .env
docker compose up -d postgres
alembic upgrade head

uvicorn gos.main:app --reload
```

Then:

- **API docs — <http://localhost:8000/docs>** (interactive; the only UI so far)
- OpenAPI schema — <http://localhost:8000/openapi.json>
- Liveness — <http://localhost:8000/health>
- Readiness — <http://localhost:8000/ready>

There is no application UI yet, and that is deliberate: no screen is
hard-coded, so screens cannot exist before the metadata engine that defines
them. See [the roadmap](docs/architecture/roadmap.md) — metadata is Phase 2, the
UI runtime that renders it is Phase 3.

Swagger UI is served from assets vendored in `src/gos/api/static/`, so the docs
work with no internet access.

Try the platform itself — sign up a tenant and use the token it returns:

```bash
curl -X POST localhost:8000/api/v1/identity/tenants \
  -H 'Content-Type: application/json' \
  -d '{"tenant_name":"Acme Inc","tenant_slug":"acme","email":"owner@acme.io",
       "password":"correct horse battery","display_name":"Owner"}'
```

...then start a conversation and connect to `/api/v1/messaging/ws?token=<access_token>`
with any WebSocket client to see a message pushed the instant another user sends it.

### Common tasks

```bash
make install    # dependencies
make test       # pytest
make lint       # ruff + mypy
make fmt        # ruff format
make check      # lint + test, what CI runs
make migrate    # alembic upgrade head
make revision m="add users table"
```

---

## Layout

```
src/gos/
├── kernel/              # capabilities and contracts — depends on no infrastructure
│   ├── config.py        # settings, validated once at startup
│   ├── errors.py        # the error taxonomy
│   ├── context.py       # ambient actor / tenant / request context
│   ├── logging.py       # structured logging with automatic context binding
│   ├── container.py     # capability container (DI)
│   ├── modules.py       # module contract and lifecycle registry
│   ├── clock.py         # time as an injected capability
│   ├── ids.py           # UUIDv7
│   ├── domain/          # Entity, AggregateRoot, ValueObject
│   ├── events/          # DomainEvent, EventBus, InProcessEventBus
│   └── contracts/       # Cache, ObjectStorage, SecretStore, Repository, UnitOfWork
├── platform/            # infrastructure implementations of those contracts
│   ├── db/              # SQLAlchemy base, session, unit of work, kernel tables
│   └── observability/   # event journal
├── api/                 # HTTP presentation: app factory, middleware, error mapping
├── modules/             # business modules
│   ├── identity/        # tenants, users, roles, auth — domain/application/infrastructure/presentation
│   └── messaging/       # conversations, messages, WebSocket push — same layering
├── bootstrap.py         # the composition root
└── main.py              # ASGI entry point
```

The dependency arrow points one way:

```
presentation → application → domain ← infrastructure
```

`kernel/` never imports `platform/`, `api/` or `modules/`. Infrastructure
implements interfaces the inner layers define. The only file allowed to know
both a contract and its implementation is `bootstrap.py`.

---

## The ideas the code is built on

**Contracts, not vendors.** `Cache`, `ObjectStorage`, `SecretStore`,
`EventBus` and `Repository` are `Protocol`s. Redis, S3, Kafka and PostgreSQL are
deployment choices bound in one file. Replacing one is a new adapter, not a
rewrite.

**Modular monolith first.** Services are separated when there is a reason —
independent scaling, deployment, isolation, ownership — not because
microservices are fashionable. The module boundaries are drawn now so the split
is possible later; the network hop is not paid for until it buys something.

**Events carry provenance.** An aggregate *records* events; it never publishes
them. The unit of work publishes them after the transaction commits, so nothing
downstream can react to a change that was rolled back. Each event picks up its
correlation id, causing request, actor and tenant from the ambient context
automatically.

**Ambient context, deliberately.** Request id, correlation id, actor and tenant
live in context variables set once by the middleware. Logs, events and audit
records read them implicitly, so the domain layer never has to carry plumbing
through its signatures.

**Errors are classified.** The domain raises `NotFoundError` and has no opinion
about 404; `api/errors.py` holds that opinion in one place. Responses are RFC
9457 problem documents carrying a stable `code` and the `request_id`. Server
errors log the cause and return a generic message — internals never leak.

**Multi-tenancy at the data model, not the feature list.** Tables carry
`tenant_id` from the first migration because retrofitting it onto a populated
database is agonising. Full isolation is a later phase; the column is what has
to exist before there is data.

**Audit for free.** Every event that crosses the bus is journalled to an
append-only table with its actor, tenant and correlation id — a kernel
guarantee, not something a module can forget to opt into.

The rules these follow are in
[`docs/architecture/engineering-standards.md`](docs/architecture/engineering-standards.md),
and the decisions behind them in [`docs/adr/`](docs/adr/).

---

## Contributing

Every feature goes on its own branch, carries tests, and is reviewed. A feature
is complete when the architecture holds, the domain logic is separated, tests
exist, errors are handled, logging and observability are in place, migrations
are written, the API documentation is current, and the review is done — not when
it first works.
