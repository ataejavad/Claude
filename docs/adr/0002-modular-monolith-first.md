# 0002 — Start as a modular monolith

**Status:** Accepted
**Date:** 2026-08-13

## Context

The platform is specified as microservices-oriented: autonomous services owning
their logic, data, APIs, events, configuration and security. That is the right
*target* shape for a system of this ambition.

It is the wrong starting shape. A microservice architecture buys independent
deployment, independent scaling and strong isolation, and pays for them with
network calls between things that used to be function calls, distributed
transactions, eventual consistency, service discovery, distributed tracing, and
a deployment topology to operate. Those costs are real from day one. The
benefits only arrive when there are separate teams shipping on separate
schedules, or a component whose load profile genuinely differs.

The specific failure mode worth naming: services split before the domain
boundaries are understood get chatty, and a system where every operation
touches four services over HTTP is a distributed monolith — all of the cost of
distribution, none of the independence.

## Decision

The platform starts as a **modular monolith**: one deployable, with hard
internal boundaries.

- Each capability is a `Module` with a name, declared dependencies, a lifecycle
  and a public surface. Modules communicate through their public interfaces and
  through domain events — never by reaching into each other's internals.
- Modules are wired by a container, so a module depends on a *contract* and not
  on whoever implements it.
- Cross-module reads go through the owning module's interface; cross-module
  writes go through events.

A module is extracted into its own service only with a stated reason:
independent scaling, independent deployment, security isolation, a different
runtime, disproportionate resource use, or independent team ownership. "It would
be more modern" is not a reason.

## Consequences

**Easier now.** One process to run, debug and deploy. Real transactions across
modules while the boundaries are still being learned. Refactoring a boundary is
a code change, not a migration and a deprecation cycle.

**Harder later.** The discipline is unenforced by the network: nothing stops
someone importing another module's internals, so review has to. If that
discipline slips, the extraction cost rises sharply — which is exactly the debt
this decision is betting against.

**What we accept.** No independent scaling until a module is extracted. That is
acceptable while the whole platform's load is small, and the module boundaries
are drawn precisely so extraction stays a contained change: the event bus is
already behind a contract (ADR-0004), the repositories are already interfaces,
and the modules already declare their dependencies explicitly.
