from __future__ import annotations

from httpx import AsyncClient

from gos.platform.db.session import Database


async def test_liveness_reports_the_service(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "alive"
    assert body["service"] == "gos-kernel-test"


async def test_liveness_ignores_a_broken_database(client: AsyncClient, database: Database) -> None:
    """A database outage must not make an orchestrator restart healthy processes."""
    await database.disconnect()

    assert (await client.get("/health")).status_code == 200


async def test_readiness_reports_dependencies(client: AsyncClient) -> None:
    response = await client.get("/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert {"name": "database", "healthy": True} in body["dependencies"]


async def test_readiness_fails_when_the_database_is_unreachable(
    client: AsyncClient, database: Database
) -> None:
    """An instance that cannot serve must be taken out of rotation, not left in it."""
    await database.disconnect()

    response = await client.get("/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert {"name": "database", "healthy": False} in body["dependencies"]
