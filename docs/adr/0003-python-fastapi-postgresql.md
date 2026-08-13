# 0003 — Build on Python, FastAPI and PostgreSQL

**Status:** Accepted
**Date:** 2026-08-13

## Context

The platform needs a runtime for its kernel and modules, an HTTP framework, and
a primary datastore. Three requirements shape the choice more than raw
throughput does:

1. **The metadata engine is the product.** Entities, fields, relationships,
   workflows and UI definitions are data that the platform interprets at
   runtime. That needs a language comfortable with dynamic structures and a
   datastore that can hold semi-structured definitions *and* enforce relational
   integrity on the records built from them.
2. **AI is a native capability, not an add-on.** The model, agent, embedding and
   vector ecosystem is overwhelmingly Python-first.
3. **The API is the primary contract** for UI, mobile, external systems,
   automation and agents alike — so schema-accurate generated documentation is
   not a nicety.

## Decision

- **Python 3.11+** as the platform runtime.
- **FastAPI** for the HTTP surface, with **Pydantic v2** for schemas and
  configuration.
- **PostgreSQL** as the primary datastore, via **SQLAlchemy 2.0** (async) and
  **Alembic** for migrations.

PostgreSQL specifically because it is the one mainstream database that is both
a strict relational store and a capable document store: `JSONB` with GIN
indexing holds metadata definitions and dynamic record payloads, while foreign
keys and transactions keep the platform's own tables honest. Adding a document
database alongside it would be a second system to operate for a capability
already present.

## Consequences

**Easier.** One datastore for both structured and semi-structured data. Generated
OpenAPI that matches the code because it *is* the code. Direct access to the AI
ecosystem when Phase 6 arrives. Async I/O throughout, which suits a platform
whose work is dominated by database and external-API waiting.

**Harder.** Python's CPU-bound performance is a real ceiling; the platform is
I/O-bound today, and a genuinely CPU-heavy component later is a candidate for
extraction into another runtime rather than a reason to change this one.
`mypy --strict` is mandatory precisely because a metadata-driven platform in a
dynamic language will otherwise become unnavigable.

**What we accept.** Vendor coupling to PostgreSQL for `JSONB` and to asyncpg as
the driver. Both sit behind SQLAlchemy and the repository interfaces, so the
coupling is contained to the infrastructure layer — but a move to a different
relational engine would be a real project, not a configuration change. Given
that PostgreSQL is open-source and self-hostable, this is not lock-in in the
sense Standard 43 is guarding against.
