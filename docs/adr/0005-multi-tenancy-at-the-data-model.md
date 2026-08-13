# 0005 — Design for multi-tenancy at the data model, not the feature set

**Status:** Accepted
**Date:** 2026-08-13

## Context

The platform must eventually support tenant isolation, per-tenant metadata,
per-tenant security policies, tenant-aware APIs and events, and multiple tenancy
models. Building all of that before there is a second tenant would be a large
amount of untested, unexercised machinery — and machinery built against
imagined requirements is usually wrong.

Deferring it entirely is worse. Multi-tenancy is not a feature that can be added
later at constant cost: it is a property of the data model. Retrofitting a
`tenant_id` onto tables with millions of rows means a backfill with no correct
default, a rewrite of every query in the system, and a window during which rows
belong to nobody.

The two halves of the problem have opposite economics, and the decision should
follow that split rather than treat "multi-tenancy" as one thing.

## Decision

Implement the part that is expensive to retrofit; defer the part that is not.

**Now:**

- `TenantScopedMixin` provides a nullable, indexed `tenant_id` on tables that
  will ever be tenant-owned, present from the first migration.
- The request context carries a `tenant_id`, and domain events capture it
  automatically, so provenance is recorded even while nothing filters on it.
- The event journal records the tenant of every event.

**Deferred until there is a second tenant:**

- Tenant resolution from the request (subdomain, header or token claim)
- Automatic query filtering and row-level security
- Per-tenant configuration, metadata and security policies
- Tenant-aware event routing
- Isolated-resource tenancy models

`tenant_id` is nullable because the platform runs single-tenant: rows created
before tenancy is switched on belong to no tenant rather than to a fabricated
one. Turning tenancy on means a backfill and a tightening to `NOT NULL` — a
migration, not a redesign.

## Consequences

**Easier.** The column and its index cost almost nothing now and are the entire
difference between "a migration" and "a rewrite" later. Provenance is being
recorded from day one, so the data will already be there when filtering is
switched on.

**Harder.** There is a window in which `tenant_id` exists but nothing enforces
it, which is a trap: code written during it may assume a single tenant. The
mitigation is that tenant scoping is read from the context rather than passed
around, so the enforcement point is one layer rather than every query.

**What we accept.** Cross-tenant isolation is not guaranteed until Phase 1
implements it. The platform must not be operated multi-tenant before then.
