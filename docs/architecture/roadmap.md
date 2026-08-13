# Roadmap

The product is a Digital Twin and Decision Intelligence platform. The kernel is
what makes that product buildable without rewriting it every time the domain
changes.

The order below is not arbitrary. Each phase is a prerequisite for the next in a
specific way: you cannot enforce permissions without identity; you cannot define
entities dynamically without permissions to attach to them; you cannot generate
a UI without entities to render; you cannot run a workflow without a UI or API
to trigger it; you cannot let an AI agent act safely without every one of those
already enforcing the rules it will be routed through.

---

## Phase 0 — Kernel foundation ✅

*What exists once the platform runs at all.*

- Configuration, validated once, secrets typed as secrets
- The error taxonomy and its single mapping onto HTTP
- Ambient request/actor/tenant context
- Structured logging with automatic context binding and credential redaction
- The capability container and the module contract
- Domain primitives: `Entity`, `AggregateRoot`, `ValueObject`, `DomainEvent`
- `EventBus` contract plus the in-process implementation
- `Cache`, `ObjectStorage`, `SecretStore`, `Repository`, `UnitOfWork` contracts
- Persistence: engine, sessions, transactional unit of work with post-commit
  event publication, `tenant_id` on every table from the first migration
- Append-only event journal
- HTTP surface: app factory, request-context middleware, problem+json errors,
  liveness and readiness probes
- Toolchain: ruff, mypy strict, pytest, Alembic, CI, ADRs

**Delivered as:** the platform starts, answers `/health` and `/ready`, and every
event that crosses the bus is journalled with its actor and correlation id.

---

## Phase 1 — Identity, tenancy, RBAC, audit ✅

*The first module, and the template every later module follows.*

- `Tenant`, `User` and `Role` aggregates, each an independent aggregate
  referencing the others only by id
- Sign-up (tenant + owner user + owner role, one transaction), login, refresh
  rotation, logout — argon2id hashing, JWT access tokens, hashed opaque
  refresh tokens
- The authenticated `Actor` replacing the anonymous one in the request context
  (`presentation/dependencies.py::get_current_actor`)
- Granular permissions (`user.read`, `role.manage`, …) validated by shape, not
  a closed catalog; a `requires(permission)` dependency enforces them per route
- Audit for free: every identity event (`identity.user_registered`,
  `identity.user_authentication_failed`, `identity.role_assigned`, …) lands in
  the platform event journal automatically, with no separate audit code

**Delivered as:** `POST /api/v1/identity/tenants` through
`POST /api/v1/identity/users/{id}/roles` — sign-up, login, refresh, logout,
user and role management, all tenant-isolated and permission-checked.

**Why first:** every subsequent capability needs an actor to attribute work to
and a permission to check. Retrofitting authorization is how platforms end up
with `if user.is_admin` scattered through them. This module never has one —
even the seeded "owner" role only works because it was granted permissions
(`test_owner_permission_check_is_never_a_role_name_bypass` asserts it).

---

## Messaging — built ahead of schedule, on top of Phase 1 ✅

*A user-facing capability, added because it was requested — not part of the
phase sequence above, and not a prerequisite for anything after it.*

Direct and group conversations, plus voice and video calling, backed by a
self-hosted Matrix homeserver (Synapse) rather than a GOS-owned domain model
([ADR-0009](../adr/0009-replace-messaging-with-self-hosted-matrix.md), which
superseded an earlier from-scratch implementation documented in
[ADR-0008](../adr/0008-in-process-websocket-fan-out.md)).
`src/gos/modules/messaging/` owns no data of its own now — its entire
responsibility is bridging an authenticated GOS actor into a Matrix session:

- A Matrix account is provisioned per GOS user, its localpart deterministically
  derived from the user's UUID (`domain/matrix_identity.py`) rather than
  anything guessable from another tenant
- `POST /messaging/session` is the module's one route: it provisions (if
  needed) and hands back a Matrix access token, minted via Synapse's admin
  APIs — no Matrix password ever exists for a GOS user
- Everything else — rooms, message history, typing, presence, and
  voice/video calls — happens directly between the frontend (`matrix-js-sdk`)
  and Synapse, with no further GOS backend involvement
- Multi-tenancy is enforced at the application layer, not by Synapse: the
  frontend only ever resolves conversation counterparties through GOS's own
  tenant-scoped `/identity/users`, never a Matrix directory search

**Delivered as:** `POST /api/v1/messaging/session`, a self-hosted Synapse
(`matrix-synapse` in `docker-compose.yml`, its own dedicated Postgres) and a
`coturn` TURN server for WebRTC calling — verified end-to-end against the
real stack, not mocked: two GOS users provisioned into real Matrix accounts,
a direct-message thread deduplicated across repeated "start DM" clicks
(Matrix has no built-in equivalent to the old backend's `find_direct`),
live message delivery in both directions with no page reload, and a
TURN-relayed voice call that reaches `Connected` and tears down cleanly on
hang-up.

---

## Phase 2 — Metadata engine

*Where the platform stops being an application.*

- `EntityDefinition`, `FieldDefinition`, `RelationshipDefinition` as data
- A metadata registry with validation, versioning and tenant scoping
- Dynamic record storage and a generic CRUD API driven by those definitions
- Per-entity and per-field permissions resolved from Phase 1
- Metadata change events, so caches and UIs invalidate themselves

**Why here:** this is the principle "configuration and platform definition
belong to the data model, not the source code" becoming executable. Everything
after it consumes metadata rather than hard-coded types.

---

## Phase 3 — Metadata-driven UI runtime

- Page, layout, form, table, field, action and navigation definitions
- A UI-definition API the frontend consumes at runtime
- Client-side rendering of screens with no per-screen frontend code
- Validation and visibility rules resolved from metadata and permissions

---

## Phase 4 — Workflow and rules engine

- Workflow definitions as metadata; a durable execution engine
- Event-triggered, schedule-triggered and manually-triggered processes
- A rules engine for conditions, guards and derived values
- Human tasks, approvals, timers, compensation

---

## Phase 5 — Integrations and the execution layer

- The `Integration` contract: capabilities, config schema, auth, health, error
  mapping, rate limits, timeouts, retries, circuit breaking
- Provider adapters behind capability interfaces (`GitProvider`,
  `NotificationProvider`, …)
- A tool registry describing external software as a managed capability
- `ExecutionEngine` with container-isolated execution: resource limits,
  timeouts, no ambient access to host, network or secrets
- Plugin lifecycle with capability-based, least-privilege permissions

**Why this late:** executing third-party code safely requires the permission
model, the audit trail and the event journal to already exist. Building it
earlier means building it twice.

---

## Phase 6 — AI layer

- `LlmProvider` contract with adapters; no vendor in business code
- An agent runtime whose tools are the platform's own APIs
- Agents authenticated as `Actor(kind="agent")`, authorized by the *same*
  permission checks as humans, and audited through the same journal
- Context assembly from metadata, records and knowledge sources

**The load-bearing decision:** agents get no parallel authorization framework.
An agent that cannot be given a permission cannot use a capability — which is
only true because Phases 1 through 5 put every capability behind one check.

---

## Phase 7 — Digital twin and decision intelligence

- The twin: a graph over the user's entities, resources, relationships and
  activities, continuously updated from connected sources
- Environment modelling: external signals, and the two-way influence between
  the user and their surroundings
- Goals, gap analysis, candidate paths, staged plans, dependencies and risks
- Simulation of decisions and their projected consequences
- Continuous re-planning as circumstances change

This is the product. Phases 0–6 exist so that it can be expressed as metadata,
workflows, integrations and agents rather than as another codebase.
