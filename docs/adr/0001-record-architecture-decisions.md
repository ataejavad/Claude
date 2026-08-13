# 0001 — Record architecture decisions

**Status:** Accepted
**Date:** 2026-08-13

## Context

This platform is meant to be developed by multiple teams over years. Its
architecture makes several decisions that look arbitrary from the outside and
are expensive to revisit: a modular monolith rather than microservices, an
in-process event bus rather than a broker, `tenant_id` columns on tables in a
single-tenant deployment.

Without a record, each of these will be re-argued from scratch by whoever
encounters it next — or worse, "corrected" by someone who assumes it was an
oversight. Code shows what was decided. It does not show what was rejected, or
why.

## Decision

Significant architectural decisions are recorded as ADRs in `docs/adr/`,
numbered sequentially, in the format described in the README there.

An accepted ADR is immutable. When a decision changes, write a new ADR that
supersedes it and link both directions.

A decision is "significant" if reversing it would require changing code in
several modules, if it constrains what can be built later, or if a reasonable
engineer would ask "why on earth is it like this?".

## Consequences

Decisions carry their reasoning, so the reasoning can be checked against
changed circumstances rather than re-derived from guesswork. New contributors
have a readable history of the platform's thinking.

The cost is discipline: an ADR written after the fact is worth much less than
one written while the alternatives are still live. Reviewers should ask for one
when a pull request makes a decision of this kind.
