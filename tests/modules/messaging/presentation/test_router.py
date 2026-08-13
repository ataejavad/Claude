"""End-to-end HTTP tests against the real app, real (SQLite) database, and
both `IdentityModule` and `MessagingModule` wired exactly as
`bootstrap.default_modules()` wires them."""

from __future__ import annotations

from httpx import AsyncClient

IDENTITY = "/api/v1/identity"
MESSAGING = "/api/v1/messaging"


async def _sign_up(client: AsyncClient, *, slug: str, email: str, name: str) -> dict:
    response = await client.post(
        f"{IDENTITY}/tenants",
        json={
            "tenant_name": slug,
            "tenant_slug": slug,
            "email": email,
            "password": "correct horse battery",
            "display_name": name,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _invite(client: AsyncClient, *, owner_token: str, email: str, name: str) -> dict:
    response = await client.post(
        f"{IDENTITY}/users",
        headers=_auth(owner_token),
        json={"email": email, "password": "another long password", "display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _login(client: AsyncClient, *, slug: str, email: str, password: str) -> str:
    response = await client.post(
        f"{IDENTITY}/auth/login",
        json={"tenant_slug": slug, "email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestDirectConversations:
    async def test_starting_a_dm_creates_a_conversation_with_both_users(
        self, client: AsyncClient
    ) -> None:
        alice = await _sign_up(client, slug="acme", email="alice@acme.io", name="Alice")
        bob = await _invite(
            client, owner_token=alice["tokens"]["access_token"], email="bob@acme.io", name="Bob"
        )

        response = await client.post(
            f"{MESSAGING}/conversations/direct",
            headers=_auth(alice["tokens"]["access_token"]),
            json={"user_id": bob["id"]},
        )

        assert response.status_code == 201
        body = response.json()
        assert set(body["participant_ids"]) == {alice["user"]["id"], bob["id"]}

    async def test_starting_the_same_dm_twice_returns_the_same_conversation(
        self, client: AsyncClient
    ) -> None:
        alice = await _sign_up(client, slug="acme", email="alice@acme.io", name="Alice")
        bob = await _invite(
            client, owner_token=alice["tokens"]["access_token"], email="bob@acme.io", name="Bob"
        )
        auth = _auth(alice["tokens"]["access_token"])

        first = await client.post(
            f"{MESSAGING}/conversations/direct", headers=auth, json={"user_id": bob["id"]}
        )
        second = await client.post(
            f"{MESSAGING}/conversations/direct", headers=auth, json={"user_id": bob["id"]}
        )

        assert first.json()["id"] == second.json()["id"]

    async def test_requires_authentication(self, client: AsyncClient) -> None:
        response = await client.post(
            f"{MESSAGING}/conversations/direct",
            json={"user_id": "019ffa00-0000-7000-8000-000000000000"},
        )
        assert response.status_code == 401


class TestMessaging:
    async def test_a_participant_can_send_and_read(self, client: AsyncClient) -> None:
        alice = await _sign_up(client, slug="acme", email="alice@acme.io", name="Alice")
        bob = await _invite(
            client, owner_token=alice["tokens"]["access_token"], email="bob@acme.io", name="Bob"
        )
        auth = _auth(alice["tokens"]["access_token"])
        conversation = (
            await client.post(
                f"{MESSAGING}/conversations/direct", headers=auth, json={"user_id": bob["id"]}
            )
        ).json()

        sent = await client.post(
            f"{MESSAGING}/conversations/{conversation['id']}/messages",
            headers=auth,
            json={"body": "hello bob"},
        )
        assert sent.status_code == 201
        assert sent.json()["body"] == "hello bob"

        history = await client.get(
            f"{MESSAGING}/conversations/{conversation['id']}/messages", headers=auth
        )
        assert history.status_code == 200
        assert [m["body"] for m in history.json()] == ["hello bob"]

    async def test_a_stranger_cannot_read_or_post(self, client: AsyncClient) -> None:
        alice = await _sign_up(client, slug="acme", email="alice@acme.io", name="Alice")
        bob = await _invite(
            client, owner_token=alice["tokens"]["access_token"], email="bob@acme.io", name="Bob"
        )
        conversation = (
            await client.post(
                f"{MESSAGING}/conversations/direct",
                headers=_auth(alice["tokens"]["access_token"]),
                json={"user_id": bob["id"]},
            )
        ).json()

        eve = await _sign_up(client, slug="eveco", email="eve@eveco.io", name="Eve")
        eve_auth = _auth(eve["tokens"]["access_token"])

        read = await client.get(
            f"{MESSAGING}/conversations/{conversation['id']}/messages", headers=eve_auth
        )
        write = await client.post(
            f"{MESSAGING}/conversations/{conversation['id']}/messages",
            headers=eve_auth,
            json={"body": "let me in"},
        )

        assert read.status_code == 404
        assert write.status_code == 404
        assert read.json()["code"] == "conversation_not_found"

    async def test_an_empty_message_is_rejected_by_the_schema(self, client: AsyncClient) -> None:
        alice = await _sign_up(client, slug="acme", email="alice@acme.io", name="Alice")
        bob = await _invite(
            client, owner_token=alice["tokens"]["access_token"], email="bob@acme.io", name="Bob"
        )
        auth = _auth(alice["tokens"]["access_token"])
        conversation = (
            await client.post(
                f"{MESSAGING}/conversations/direct", headers=auth, json={"user_id": bob["id"]}
            )
        ).json()

        response = await client.post(
            f"{MESSAGING}/conversations/{conversation['id']}/messages",
            headers=auth,
            json={"body": ""},
        )
        assert response.status_code == 422


class TestGroupConversations:
    async def test_creating_a_group_includes_the_creator_and_named_members(
        self, client: AsyncClient
    ) -> None:
        alice = await _sign_up(client, slug="acme", email="alice@acme.io", name="Alice")
        bob = await _invite(
            client, owner_token=alice["tokens"]["access_token"], email="bob@acme.io", name="Bob"
        )
        auth = _auth(alice["tokens"]["access_token"])

        response = await client.post(
            f"{MESSAGING}/conversations/group",
            headers=auth,
            json={"title": "Launch Team", "participant_ids": [bob["id"]]},
        )

        assert response.status_code == 201
        body = response.json()
        assert body["kind"] == "group"
        assert set(body["participant_ids"]) == {alice["user"]["id"], bob["id"]}

    async def test_a_member_can_add_and_remove_participants(self, client: AsyncClient) -> None:
        alice = await _sign_up(client, slug="acme", email="alice@acme.io", name="Alice")
        bob = await _invite(
            client, owner_token=alice["tokens"]["access_token"], email="bob@acme.io", name="Bob"
        )
        carol = await _invite(
            client, owner_token=alice["tokens"]["access_token"], email="carol@acme.io", name="Carol"
        )
        auth = _auth(alice["tokens"]["access_token"])
        group = (
            await client.post(
                f"{MESSAGING}/conversations/group",
                headers=auth,
                json={"title": "Team", "participant_ids": [bob["id"]]},
            )
        ).json()

        added = await client.post(
            f"{MESSAGING}/conversations/{group['id']}/participants",
            headers=auth,
            json={"user_id": carol["id"]},
        )
        assert added.status_code == 204

        removed = await client.delete(
            f"{MESSAGING}/conversations/{group['id']}/participants/{bob['id']}", headers=auth
        )
        assert removed.status_code == 204

        carol_auth = _auth(
            await _login(
                client, slug="acme", email="carol@acme.io", password="another long password"
            )
        )
        carols_conversations = await client.get(f"{MESSAGING}/conversations", headers=carol_auth)
        assert [c["id"] for c in carols_conversations.json()] == [group["id"]]

    async def test_a_non_member_cannot_manage_the_group(self, client: AsyncClient) -> None:
        alice = await _sign_up(client, slug="acme", email="alice@acme.io", name="Alice")
        group = (
            await client.post(
                f"{MESSAGING}/conversations/group",
                headers=_auth(alice["tokens"]["access_token"]),
                json={"title": "Private", "participant_ids": []},
            )
        ).json()

        eve = await _sign_up(client, slug="eveco", email="eve@eveco.io", name="Eve")

        response = await client.post(
            f"{MESSAGING}/conversations/{group['id']}/participants",
            headers=_auth(eve["tokens"]["access_token"]),
            json={"user_id": eve["user"]["id"]},
        )

        assert response.status_code == 404
