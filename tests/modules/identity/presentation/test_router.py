"""End-to-end HTTP tests against the real app, real (SQLite) database, and
`IdentityModule` wired exactly as `bootstrap.default_modules()` wires it. This
is the same flow verified manually against PostgreSQL during development —
kept here so it runs on every change instead of only once."""

from __future__ import annotations

from httpx import AsyncClient

PREFIX = "/api/v1/identity"


async def _sign_up(client: AsyncClient, *, slug: str = "acme", email: str = "owner@acme.io"):
    response = await client.post(
        f"{PREFIX}/tenants",
        json={
            "tenant_name": "Acme Inc",
            "tenant_slug": slug,
            "email": email,
            "password": "correct horse battery",
            "display_name": "Owner",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestSignUp:
    async def test_returns_tenant_user_and_tokens(self, client: AsyncClient) -> None:
        body = await _sign_up(client)

        assert body["tenant"]["slug"] == "acme"
        assert body["user"]["email"] == "owner@acme.io"
        assert body["tokens"]["access_token"]
        assert body["tokens"]["refresh_token"]

    async def test_the_owner_can_immediately_use_the_access_token(
        self, client: AsyncClient
    ) -> None:
        body = await _sign_up(client)

        response = await client.get(
            f"{PREFIX}/users/me", headers=_auth(body["tokens"]["access_token"])
        )

        assert response.status_code == 200
        assert response.json()["email"] == "owner@acme.io"

    async def test_a_taken_slug_is_rejected_with_409(self, client: AsyncClient) -> None:
        await _sign_up(client)

        response = await client.post(
            f"{PREFIX}/tenants",
            json={
                "tenant_name": "Different",
                "tenant_slug": "acme",
                "email": "someone@acme.io",
                "password": "another long password",
                "display_name": "Someone",
            },
        )

        assert response.status_code == 409
        assert response.json()["code"] == "tenant_slug_taken"

    async def test_a_short_password_is_rejected_before_touching_the_database(
        self, client: AsyncClient
    ) -> None:
        response = await client.post(
            f"{PREFIX}/tenants",
            json={
                "tenant_name": "Acme",
                "tenant_slug": "acme2",
                "email": "owner@acme2.io",
                "password": "short",
                "display_name": "Owner",
            },
        )

        assert response.status_code == 422


class TestAuthentication:
    async def test_correct_credentials_return_tokens(self, client: AsyncClient) -> None:
        await _sign_up(client)

        response = await client.post(
            f"{PREFIX}/auth/login",
            json={
                "tenant_slug": "acme",
                "email": "owner@acme.io",
                "password": "correct horse battery",
            },
        )

        assert response.status_code == 200
        assert response.json()["access_token"]

    async def test_wrong_password_is_401(self, client: AsyncClient) -> None:
        await _sign_up(client)

        response = await client.post(
            f"{PREFIX}/auth/login",
            json={"tenant_slug": "acme", "email": "owner@acme.io", "password": "wrong password"},
        )

        assert response.status_code == 401
        assert response.json()["code"] == "invalid_credentials"

    async def test_no_token_on_a_protected_route_is_401(self, client: AsyncClient) -> None:
        response = await client.get(f"{PREFIX}/users/me")
        assert response.status_code == 401

    async def test_a_garbage_token_is_401_not_500(self, client: AsyncClient) -> None:
        response = await client.get(f"{PREFIX}/users/me", headers=_auth("not-a-jwt"))
        assert response.status_code == 401


class TestRefreshRotation:
    async def test_refresh_issues_a_new_refresh_token(self, client: AsyncClient) -> None:
        signup = await _sign_up(client)

        response = await client.post(
            f"{PREFIX}/auth/refresh",
            json={"refresh_token": signup["tokens"]["refresh_token"]},
        )

        assert response.status_code == 200
        assert response.json()["refresh_token"] != signup["tokens"]["refresh_token"]

    async def test_the_old_refresh_token_is_rejected_after_rotation(
        self, client: AsyncClient
    ) -> None:
        signup = await _sign_up(client)
        old_token = signup["tokens"]["refresh_token"]

        await client.post(f"{PREFIX}/auth/refresh", json={"refresh_token": old_token})
        reused = await client.post(f"{PREFIX}/auth/refresh", json={"refresh_token": old_token})

        assert reused.status_code == 401

    async def test_logout_revokes_the_refresh_token(self, client: AsyncClient) -> None:
        signup = await _sign_up(client)
        token = signup["tokens"]["refresh_token"]

        logout = await client.post(f"{PREFIX}/auth/logout", json={"refresh_token": token})
        assert logout.status_code == 204

        reused = await client.post(f"{PREFIX}/auth/refresh", json={"refresh_token": token})
        assert reused.status_code == 401


class TestRoleBasedAccessControl:
    async def test_a_member_without_user_read_is_forbidden(self, client: AsyncClient) -> None:
        owner = await _sign_up(client)
        invite = await client.post(
            f"{PREFIX}/users",
            headers=_auth(owner["tokens"]["access_token"]),
            json={
                "email": "member@acme.io",
                "password": "another long password",
                "display_name": "Member",
            },
        )
        assert invite.status_code == 201

        login = await client.post(
            f"{PREFIX}/auth/login",
            json={
                "tenant_slug": "acme",
                "email": "member@acme.io",
                "password": "another long password",
            },
        )
        member_token = login.json()["access_token"]

        response = await client.get(f"{PREFIX}/users", headers=_auth(member_token))

        assert response.status_code == 403
        assert response.json()["code"] == "authorization_error"

    async def test_granting_a_role_takes_effect_on_the_next_login(
        self, client: AsyncClient
    ) -> None:
        owner = await _sign_up(client)
        owner_auth = _auth(owner["tokens"]["access_token"])

        invite = await client.post(
            f"{PREFIX}/users",
            headers=owner_auth,
            json={
                "email": "member@acme.io",
                "password": "another long password",
                "display_name": "Member",
            },
        )
        member_id = invite.json()["id"]

        role = await client.post(
            f"{PREFIX}/roles",
            headers=owner_auth,
            json={"name": "support", "permissions": ["user.read"]},
        )
        role_id = role.json()["id"]

        assign = await client.post(
            f"{PREFIX}/users/{member_id}/roles", headers=owner_auth, json={"role_id": role_id}
        )
        assert assign.status_code == 204

        login = await client.post(
            f"{PREFIX}/auth/login",
            json={
                "tenant_slug": "acme",
                "email": "member@acme.io",
                "password": "another long password",
            },
        )
        member_token = login.json()["access_token"]

        response = await client.get(f"{PREFIX}/users", headers=_auth(member_token))

        assert response.status_code == 200
        assert len(response.json()) == 2

    async def test_owner_permission_check_is_never_a_role_name_bypass(
        self, client: AsyncClient
    ) -> None:
        """Standard 27: even the 'owner' role only works because it was
        granted the permission — an empty-permission role must be refused
        exactly like any other actor with no grant."""
        owner = await _sign_up(client)
        owner_auth = _auth(owner["tokens"]["access_token"])

        invite = await client.post(
            f"{PREFIX}/users",
            headers=owner_auth,
            json={
                "email": "powerless-owner@acme.io",
                "password": "another long password",
                "display_name": "Powerless",
            },
        )
        powerless_id = invite.json()["id"]

        role = await client.post(
            f"{PREFIX}/roles",
            headers=owner_auth,
            json={"name": "owner-in-name-only", "permissions": []},
        )
        await client.post(
            f"{PREFIX}/users/{powerless_id}/roles",
            headers=owner_auth,
            json={"role_id": role.json()["id"]},
        )

        login = await client.post(
            f"{PREFIX}/auth/login",
            json={
                "tenant_slug": "acme",
                "email": "powerless-owner@acme.io",
                "password": "another long password",
            },
        )
        token = login.json()["access_token"]

        response = await client.get(f"{PREFIX}/users", headers=_auth(token))
        assert response.status_code == 403


class TestTenantIsolation:
    async def test_a_second_tenants_owner_cannot_see_the_firsts_users(
        self, client: AsyncClient
    ) -> None:
        await _sign_up(client, slug="acme", email="owner@acme.io")
        other = await _sign_up(client, slug="other-co", email="owner@other.io")

        response = await client.get(
            f"{PREFIX}/users", headers=_auth(other["tokens"]["access_token"])
        )

        assert response.status_code == 200
        emails = [u["email"] for u in response.json()]
        assert emails == ["owner@other.io"]

    async def test_login_is_scoped_to_the_named_tenant(self, client: AsyncClient) -> None:
        """The same email in two tenants must not let a login for one tenant
        succeed against the other."""
        await _sign_up(client, slug="acme", email="shared@example.com")
        await _sign_up(client, slug="other-co", email="owner@other.io")

        response = await client.post(
            f"{PREFIX}/auth/login",
            json={
                "tenant_slug": "other-co",
                "email": "shared@example.com",
                "password": "correct horse battery",
            },
        )

        assert response.status_code == 401
