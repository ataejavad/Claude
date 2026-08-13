"""Identity: tenants, users, roles, authentication and authorization.

Phase 1. The first business module, and the template later ones follow — every
capability a module needs (persistence, events, errors, context) already
existed in the kernel before this was written.

Everything after this module reads the actor and its permissions from the
request context; this module is what puts a real one there instead of the
anonymous actor the middleware establishes by default.
"""
