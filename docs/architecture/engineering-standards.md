# Engineering standards

The rules the platform is built to. They exist to keep a large, long-lived
codebase changeable by many people over many years — not to be followed for
their own sake. Where a rule stops serving that goal, change the rule in an ADR
rather than quietly ignoring it.

---

## Architecture

1. **The core must not depend on infrastructure implementations.** Business code
   depends on `Cache`, never on `RedisCache`; on `ObjectStorage`, never on S3.
2. **Business logic never lives in an API controller.** A capability reachable
   only through the UI is unavailable to mobile clients, external systems,
   automation and AI agents.
3. **Every external system is reached through an adapter.** No vendor SDK in
   business code, and no `if provider == "github"` chains.
4. **External software execution is isolated and controlled.** Never
   `os.system(user_input)`; always through the execution layer, with limits.
5. **Modularity before microservices.** Split a service out when there is a
   reason — independent scaling, deployment, isolation, ownership — not because
   distribution sounds scalable.
6. **Every component has one clearly defined responsibility.**
7. **The simplest maintainable solution wins.** Do not introduce an abstraction
   because a pattern for it exists.

### Layers

```
presentation → application → domain ← infrastructure
```

| Layer | Contains | Must not contain |
|---|---|---|
| Domain | entities, value objects, domain services, events, rules, repository interfaces | HTTP, SQL, Redis, external clients, framework code |
| Application | use cases, command/query handlers, transaction coordination | infrastructure implementations |
| Infrastructure | drivers, clients, adapters, ORM mappings | business rules |
| Presentation | routes, schemas, serialisation | business rules |

The domain must stay executable and testable without starting the platform.

---

## Code

8. **Dependencies are injected, never constructed inside a service.**
9. **Type hints everywhere; `Any` is a last resort.** `mypy --strict` passes.
10. **Errors are explicit and classified.** Never `except: pass`. Every
    deliberate failure is a `GosError` subclass with a stable `code`.
11. **Internal detail never leaks through a public API.** Server errors log the
    cause and return a generic message.
12. **Structured logging only.** No `print()`. No passwords, keys, tokens or
    session secrets — ever, redaction notwithstanding.

---

## Data

13. **Every schema change is a migration.** Manual production schema edits are
    prohibited. CI fails when a model has drifted from the migrations.
14. **Tables have clear ownership.** Kernel tables in `platform/db/models.py`;
    a module's tables in that module.
15. **Indexes are justified; N+1 queries are not.**
16. **JSONB is for genuinely flexible metadata**, not an excuse to avoid
    modelling.
17. **Redis is never the source of truth.** The system stays operationally
    understandable if the cache disappears.

---

## Events

18. **Events are explicit, versioned, documented, small and stable.**
19. **Consumers depend on the topic, never on the producer's implementation.**
20. **Handlers must be idempotent.** Processing the same event twice must not
    corrupt state — the in-process bus delivers at most once, a broker-backed
    one will deliver at least once, and code must survive the stricter case.
21. **A failing handler never fails the publisher.**

---

## APIs

22. **Every public API is versioned** (`/api/v1/...`).
23. **Requests and responses have declared schemas.** OpenAPI is generated, not
    written.
24. **Breaking changes require a version, documentation, and a migration path.**

---

## Security

25. **Authentication and authorization stay separate concerns.**
26. **Permissions are granular** (`project.read`, `plugin.install`). Never
    `if user.is_admin` as the authorization model.
27. **Least privilege everywhere.** Plugins are untrusted until explicitly
    trusted, and receive capabilities rather than blanket access.
28. **No secret in source control.** Ever, in any form, including test fixtures.
29. **Security-sensitive actions produce audit records.**

---

## External systems

30. **Every external call has a connection timeout and a read timeout.** Never
    let a call hang indefinitely.
31. **Assume failure:** timeout, rate limit, network error, auth failure,
    malformed response, partial success. Retries, backoff, circuit breakers and
    fallbacks where they fit — and never blind retries on non-idempotent
    operations.
32. **One failing external service must not take the platform down.**
33. **Every execution has a timeout, resource limits, a captured exit status and
    a recorded result.**

---

## Testing

34. **No significant feature merges without tests.** Unit, integration and API
    at minimum; end-to-end for critical flows.
35. **Tests are deterministic and independently executable.** Injected clocks,
    not `sleep`.
36. **Business logic carries strong unit coverage** and does not need a database
    to be tested.

---

## Process

37. **Every feature on its own branch**, with a meaningful commit message. Not
    `fix`, `update`, `final2`.
38. **Pull requests state** the change, the reason, the testing performed, and
    the architectural, security and compatibility impact.
39. **No production code merges without review**, considering architecture,
    security, correctness, performance, tests, error handling, observability,
    maintainability and backward compatibility.
40. **Important modules are documented**: purpose, responsibilities, public
    interfaces, dependencies, configuration, APIs, events, failure modes,
    security considerations, operational requirements.
41. **Significant decisions become ADRs.**
42. **New technology needs a justification**: the problem, the current
    limitation, alternatives, operational cost, security impact, maintenance
    cost, migration strategy. Technology must solve a real problem.
43. **Every dependency needs a reason.** Security, licence, maintenance,
    stability, size, lock-in. Do not add a library for something simple.
44. **Measure before optimising.** Profiles and benchmarks, not intuition.

---

## Definition of done

A feature is complete when — and only when — all of the following hold:

- [ ] The architecture is respected and the domain logic is separated
- [ ] Interfaces exist where an implementation should be replaceable
- [ ] Tests are written and pass
- [ ] Security has been considered and permissions are enforced
- [ ] Errors are handled and classified
- [ ] Logging and observability are in place
- [ ] Migrations exist where the schema changed
- [ ] API documentation is current
- [ ] External integrations have timeout and retry policies
- [ ] External execution is isolated
- [ ] Documentation is updated
- [ ] Code review is complete

A feature is not complete merely because it works.
