"""HTTP routes for identity. Each handler validates input via its schema,
calls exactly one use case, and maps the result — no business logic lives
here (Golden Rule 2)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from gos.kernel.context import Actor, require_context
from gos.kernel.errors import AuthenticationError
from gos.modules.identity.application.contracts import TokenPair
from gos.modules.identity.application.use_cases import (
    AssignRole,
    AuthenticateUser,
    CreateRole,
    InviteUser,
    ListRoles,
    ListUsers,
    LogOut,
    RefreshAccessToken,
    SignUpTenant,
)
from gos.modules.identity.domain.errors import UserNotFoundError
from gos.modules.identity.domain.permissions import ROLE_MANAGE, USER_MANAGE, USER_READ
from gos.modules.identity.domain.role import Role
from gos.modules.identity.domain.tenant import Tenant
from gos.modules.identity.domain.user import User
from gos.modules.identity.presentation.dependencies import get_current_actor, requires
from gos.modules.identity.presentation.schemas import (
    AssignRoleRequest,
    CreateRoleRequest,
    InviteUserRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RoleResponse,
    SignUpRequest,
    SignUpResponse,
    TenantResponse,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/identity", tags=["identity"])


def _tenant_response(tenant: Tenant) -> TenantResponse:
    return TenantResponse(
        id=tenant.id, name=tenant.name, slug=tenant.slug, status=tenant.status.value
    )


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        display_name=user.display_name,
        status=user.status.value,
        role_ids=sorted(user.role_ids),
    )


def _role_response(role: Role) -> RoleResponse:
    return RoleResponse(
        id=role.id,
        tenant_id=role.tenant_id,
        name=role.name,
        permissions=sorted(role.permissions),
    )


def _token_response(tokens: TokenPair) -> TokenResponse:
    return TokenResponse(
        access_token=tokens.access_token,
        access_token_expires_at=tokens.access_token_expires_at,
        refresh_token=tokens.refresh_token,
        refresh_token_expires_at=tokens.refresh_token_expires_at,
    )


def _require_tenant() -> UUID:
    ctx = require_context()
    if ctx.tenant_id is None:
        raise AuthenticationError("No tenant is bound to this request.")
    return ctx.tenant_id


@router.post(
    "/tenants",
    response_model=SignUpResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a tenant and its first user",
)
async def sign_up(body: SignUpRequest, request: Request) -> SignUpResponse:
    use_case: SignUpTenant = request.app.state.container.resolve(SignUpTenant)
    result = await use_case.execute(
        tenant_name=body.tenant_name,
        tenant_slug=body.tenant_slug,
        email=body.email,
        password=body.password,
        display_name=body.display_name,
    )
    return SignUpResponse(
        tenant=_tenant_response(result.tenant),
        user=_user_response(result.owner),
        tokens=_token_response(result.tokens),
    )


@router.post("/auth/login", response_model=TokenResponse, summary="Exchange credentials for tokens")
async def login(body: LoginRequest, request: Request) -> TokenResponse:
    use_case: AuthenticateUser = request.app.state.container.resolve(AuthenticateUser)
    tokens = await use_case.execute(
        tenant_slug=body.tenant_slug, email=body.email, password=body.password
    )
    return _token_response(tokens)


@router.post("/auth/refresh", response_model=TokenResponse, summary="Rotate a refresh token")
async def refresh(body: RefreshRequest, request: Request) -> TokenResponse:
    use_case: RefreshAccessToken = request.app.state.container.resolve(RefreshAccessToken)
    tokens = await use_case.execute(raw_refresh_token=body.refresh_token)
    return _token_response(tokens)


@router.post(
    "/auth/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke a refresh token"
)
async def logout(body: LogoutRequest, request: Request) -> None:
    use_case: LogOut = request.app.state.container.resolve(LogOut)
    await use_case.execute(raw_refresh_token=body.refresh_token)


@router.get("/users/me", response_model=UserResponse, summary="The authenticated user")
async def get_me(request: Request, actor: Actor = Depends(get_current_actor)) -> UserResponse:
    use_case: ListUsers = request.app.state.container.resolve(ListUsers)
    users = await use_case.execute(tenant_id=_require_tenant())
    for user in users:
        if str(user.id) == actor.id:
            return _user_response(user)
    raise UserNotFoundError("The authenticated user no longer exists.")


@router.get("/users", response_model=list[UserResponse], summary="List users in the tenant")
async def list_users(
    request: Request, actor: Actor = Depends(requires(USER_READ))
) -> list[UserResponse]:
    use_case: ListUsers = request.app.state.container.resolve(ListUsers)
    users = await use_case.execute(tenant_id=_require_tenant())
    return [_user_response(user) for user in users]


@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a user in the tenant",
)
async def invite_user(
    body: InviteUserRequest, request: Request, actor: Actor = Depends(requires(USER_MANAGE))
) -> UserResponse:
    use_case: InviteUser = request.app.state.container.resolve(InviteUser)
    user = await use_case.execute(
        tenant_id=_require_tenant(),
        email=body.email,
        password=body.password,
        display_name=body.display_name,
    )
    return _user_response(user)


@router.get("/roles", response_model=list[RoleResponse], summary="List roles in the tenant")
async def list_roles(
    request: Request, actor: Actor = Depends(requires(ROLE_MANAGE))
) -> list[RoleResponse]:
    use_case: ListRoles = request.app.state.container.resolve(ListRoles)
    roles = await use_case.execute(tenant_id=_require_tenant())
    return [_role_response(role) for role in roles]


@router.post(
    "/roles",
    response_model=RoleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a role",
)
async def create_role(
    body: CreateRoleRequest, request: Request, actor: Actor = Depends(requires(ROLE_MANAGE))
) -> RoleResponse:
    use_case: CreateRole = request.app.state.container.resolve(CreateRole)
    role = await use_case.execute(
        tenant_id=_require_tenant(), name=body.name, permissions=frozenset(body.permissions)
    )
    return _role_response(role)


@router.post(
    "/users/{user_id}/roles",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Assign a role to a user",
)
async def assign_role(
    user_id: UUID,
    body: AssignRoleRequest,
    request: Request,
    actor: Actor = Depends(requires(ROLE_MANAGE)),
) -> None:
    use_case: AssignRole = request.app.state.container.resolve(AssignRole)
    await use_case.execute(tenant_id=_require_tenant(), user_id=user_id, role_id=body.role_id)
