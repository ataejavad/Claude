"""FastAPI dependencies: authentication and permission enforcement.

`get_current_actor` is what replaces the anonymous actor the request-context
middleware establishes by default (`api/middleware.py`) with a real,
authenticated one — every route after this module exists reads the actor from
the ambient context exactly as before, so nothing downstream has to know
authentication exists.
"""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from dataclasses import replace
from typing import Any

from fastapi import Depends, Header, Request

from gos.kernel.context import Actor, require_context, set_context
from gos.kernel.errors import AuthorizationError
from gos.modules.identity.application.contracts import TokenService
from gos.modules.identity.domain.errors import InvalidTokenError

_BEARER_PREFIX = "Bearer "


async def get_current_actor(
    request: Request,
    authorization: str | None = Header(default=None),
) -> Actor:
    """Verify the bearer token and bind the resulting actor into the request
    context, so events, logs and audit records raised for the rest of this
    request carry the real caller rather than 'anonymous'."""
    if authorization is None or not authorization.startswith(_BEARER_PREFIX):
        raise InvalidTokenError("An 'Authorization: Bearer <token>' header is required.")

    token_service: TokenService = request.app.state.container.resolve(TokenService)
    claims = token_service.verify_access_token(authorization[len(_BEARER_PREFIX) :])

    actor = Actor(
        id=str(claims.user_id),
        kind="user",
        display_name=claims.display_name,
        permissions=claims.permissions,
    )

    ctx = require_context()
    set_context(replace(ctx, actor=actor, tenant_id=claims.tenant_id))
    return actor


def requires(permission: str) -> Callable[..., Coroutine[Any, Any, Actor]]:
    """A dependency that requires `permission`, e.g. `Depends(requires("user.manage"))`.

    Standard 27: this checks the actor's granted permission set, never a role
    name or an `is_admin` flag — an owner can do more only because the owner
    role was granted more permissions, not because of who they are.
    """

    async def dependency(actor: Actor = Depends(get_current_actor)) -> Actor:
        if not actor.has_permission(permission):
            raise AuthorizationError(f"Missing permission '{permission}'.")
        return actor

    return dependency
