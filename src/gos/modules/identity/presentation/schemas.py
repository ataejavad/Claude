"""Request and response schemas. Standard 23: declared, not inferred."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class SignUpRequest(BaseModel):
    tenant_name: str = Field(min_length=1, max_length=200)
    tenant_slug: str = Field(min_length=3, max_length=64, pattern=r"^[a-z][a-z0-9-]*[a-z0-9]$")
    email: EmailStr
    password: str = Field(min_length=10, max_length=256)
    display_name: str = Field(default="", max_length=200)


class LoginRequest(BaseModel):
    tenant_slug: str
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    access_token_expires_at: datetime
    refresh_token: str
    refresh_token_expires_at: datetime
    token_type: str = "bearer"  # noqa: S105 — the OAuth2 field name, not a secret


class TenantResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    status: str


class UserResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    email: str
    display_name: str
    status: str
    role_ids: list[UUID]


class SignUpResponse(BaseModel):
    tenant: TenantResponse
    user: UserResponse
    tokens: TokenResponse


class InviteUserRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=256)
    display_name: str = Field(default="", max_length=200)


class CreateRoleRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    permissions: list[str] = Field(default_factory=list)


class RoleResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    permissions: list[str]


class AssignRoleRequest(BaseModel):
    role_id: UUID
