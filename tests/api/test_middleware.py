from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from gos.api.middleware import RequestContextMiddleware
from gos.kernel.context import current_context


@pytest.fixture
async def context_client() -> AsyncIterator[AsyncClient]:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    @app.get("/echo")
    async def echo() -> dict[str, str | None]:
        context = current_context()
        assert context is not None, "the middleware must establish a context"
        return {
            "request_id": context.request_id,
            "correlation_id": context.correlation_id,
            "actor_id": context.actor.id,
        }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_a_request_id_is_minted_when_none_is_supplied(
    context_client: AsyncClient,
) -> None:
    response = await context_client.get("/echo")

    assert response.headers["X-Request-ID"]
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


async def test_request_ids_are_unique_per_request(context_client: AsyncClient) -> None:
    first = await context_client.get("/echo")
    second = await context_client.get("/echo")

    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]


async def test_an_inbound_correlation_id_is_preserved(
    context_client: AsyncClient,
) -> None:
    """A request crossing several services keeps one thread to follow."""
    response = await context_client.get(
        "/echo", headers={"X-Correlation-ID": "trace-from-upstream"}
    )

    assert response.json()["correlation_id"] == "trace-from-upstream"
    assert response.headers["X-Correlation-ID"] == "trace-from-upstream"


async def test_correlation_defaults_to_the_request_id(
    context_client: AsyncClient,
) -> None:
    body = (await context_client.get("/echo")).json()

    assert body["correlation_id"] == body["request_id"]


async def test_the_caller_starts_unauthenticated(context_client: AsyncClient) -> None:
    """Authentication arrives in Phase 1; until then nobody is anybody."""
    assert (await context_client.get("/echo")).json()["actor_id"] == "anonymous"
