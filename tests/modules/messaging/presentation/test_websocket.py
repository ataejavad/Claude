"""Real-time delivery over the actual ASGI WebSocket route.

Uses Starlette's synchronous `TestClient` rather than the `client` fixture:
`httpx.AsyncClient` has no WebSocket support, and `TestClient.websocket_connect`
is the standard way to drive one against an ASGI app without a real socket.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from starlette.testclient import TestClient

from gos.api.app import create_app
from gos.bootstrap import Platform
from gos.kernel.config import Settings

IDENTITY = "/api/v1/identity"
MESSAGING = "/api/v1/messaging"


@pytest.fixture
def sync_client(settings: Settings, platform: Platform) -> Iterator[TestClient]:
    app = create_app(settings=settings, platform=platform)
    with TestClient(app) as test_client:
        yield test_client


def _sign_up(client: TestClient, *, slug: str, email: str, name: str) -> dict:
    response = client.post(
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


def _invite(client: TestClient, *, owner_token: str, email: str, name: str) -> dict:
    response = client.post(
        f"{IDENTITY}/users",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": email, "password": "another long password", "display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_a_recipient_connected_over_websocket_receives_the_push(
    sync_client: TestClient,
) -> None:
    alice = _sign_up(sync_client, slug="acme", email="alice@acme.io", name="Alice")
    bob = _invite(
        sync_client, owner_token=alice["tokens"]["access_token"], email="bob@acme.io", name="Bob"
    )
    bob_login = sync_client.post(
        f"{IDENTITY}/auth/login",
        json={"tenant_slug": "acme", "email": "bob@acme.io", "password": "another long password"},
    )
    bob_token = bob_login.json()["access_token"]

    conversation = sync_client.post(
        f"{MESSAGING}/conversations/direct",
        headers={"Authorization": f"Bearer {alice['tokens']['access_token']}"},
        json={"user_id": bob["id"]},
    ).json()

    with sync_client.websocket_connect(f"{MESSAGING}/ws?token={bob_token}") as websocket:
        sent = sync_client.post(
            f"{MESSAGING}/conversations/{conversation['id']}/messages",
            headers={"Authorization": f"Bearer {alice['tokens']['access_token']}"},
            json={"body": "hello over the wire"},
        )
        assert sent.status_code == 201

        push = websocket.receive_json()

    assert push["type"] == "message.sent"
    assert push["body"] == "hello over the wire"
    assert push["sender_id"] == alice["user"]["id"]
    assert push["conversation_id"] == conversation["id"]


def test_an_invalid_token_is_refused_at_the_handshake(sync_client: TestClient) -> None:
    with (
        pytest.raises(Exception),  # noqa: B017 — Starlette raises WebSocketDisconnect on close
        sync_client.websocket_connect(f"{MESSAGING}/ws?token=not-a-real-token") as websocket,
    ):
        websocket.receive_json()
