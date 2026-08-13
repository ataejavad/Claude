"""Ambient execution context.

Every operation in the platform runs on behalf of *someone*, inside *some*
tenant, as part of *some* request. Threading those three facts through every
function signature would poison the domain layer with plumbing, so they live in
context variables that the API middleware sets once per request and that the
logging, persistence, event, and audit layers read implicitly.

This is deliberately the only ambient state in the kernel. It is read-only to
everything except the entry-point that establishes it.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import Self
from uuid import UUID

from gos.kernel.ids import new_id

SYSTEM_ACTOR_ID = "system"
"""Actor used by migrations, schedulers and bootstrap code — never a human."""


@dataclass(frozen=True, slots=True)
class Actor:
    """Whoever is causing the current operation.

    An actor is not always a user: background jobs, plugins and AI agents act on
    the platform through the same authorization and audit path (Principle 10),
    so they are represented here as first-class actor kinds rather than as an
    exception carved into the permission checks.
    """

    id: str
    kind: str = "user"  # user | service | plugin | agent | system
    display_name: str | None = None
    permissions: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def system(cls) -> Self:
        return cls(id=SYSTEM_ACTOR_ID, kind="system", display_name="System")

    @property
    def is_system(self) -> bool:
        return self.kind == "system"

    def has_permission(self, permission: str) -> bool:
        """Check a single granular permission such as ``project.read``.

        The system actor bypasses the check; every other actor — including
        administrators — is evaluated against its explicit permission set, so
        that authorization never degenerates into ``if user.is_admin``
        (Standard 27).
        """
        return self.is_system or permission in self.permissions


@dataclass(frozen=True, slots=True)
class RequestContext:
    """The ambient facts about the operation in flight."""

    request_id: str
    correlation_id: str
    actor: Actor
    tenant_id: UUID | None = None

    @classmethod
    def background(cls, *, tenant_id: UUID | None = None) -> Self:
        """Context for work with no inbound request: schedulers, consumers, CLI."""
        request_id = new_id()
        return cls(
            request_id=request_id,
            correlation_id=request_id,
            actor=Actor.system(),
            tenant_id=tenant_id,
        )


_context: ContextVar[RequestContext | None] = ContextVar("gos_request_context", default=None)


def current_context() -> RequestContext | None:
    """The active context, or ``None`` outside of any established scope."""
    return _context.get()


def require_context() -> RequestContext:
    """The active context, raising if the caller forgot to establish one."""
    ctx = _context.get()
    if ctx is None:
        raise RuntimeError(
            "No request context is active. Wrap the operation in `use_context(...)`."
        )
    return ctx


def current_actor() -> Actor:
    """The acting identity, defaulting to the system actor outside a request."""
    ctx = _context.get()
    return ctx.actor if ctx is not None else Actor.system()


def current_tenant_id() -> UUID | None:
    """The tenant the operation belongs to, if the platform is running scoped."""
    ctx = _context.get()
    return ctx.tenant_id if ctx is not None else None


@contextmanager
def use_context(context: RequestContext) -> Iterator[RequestContext]:
    """Establish `context` for the duration of the block."""
    token: Token[RequestContext | None] = _context.set(context)
    try:
        yield context
    finally:
        _context.reset(token)


def set_context(context: RequestContext) -> Token[RequestContext | None]:
    """Set the context without a block, for middleware that unwinds manually."""
    return _context.set(context)


def reset_context(token: Token[RequestContext | None]) -> None:
    """Undo a `set_context` call."""
    _context.reset(token)
