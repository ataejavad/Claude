"""The error contract seen from outside.

These assert the two properties clients and operators depend on: a stable
machine-readable `code`, and no internal detail escaping on a server error.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from gos.api.errors import register_exception_handlers, status_for
from gos.api.middleware import RequestContextMiddleware
from gos.kernel.errors import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    DomainRuleError,
    ExternalServiceError,
    GosError,
    InfrastructureError,
    NotFoundError,
    ValidationError,
)


class Payload(BaseModel):
    count: int


@pytest.fixture
async def error_client() -> AsyncIterator[AsyncClient]:
    """A minimal app whose routes exist only to raise."""
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    @app.get("/not-found")
    async def not_found() -> None:
        raise NotFoundError("Project 7 does not exist.", details={"project_id": 7})

    @app.get("/forbidden")
    async def forbidden() -> None:
        raise AuthorizationError("Missing permission project.delete.")

    @app.get("/infrastructure")
    async def infrastructure() -> None:
        raise InfrastructureError("connection to db-primary.internal:5432 refused (user=gos_app)")

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    @app.post("/payload")
    async def payload(body: Payload) -> Payload:
        return body

    # Starlette's ServerErrorMiddleware sends the handler's response and *then*
    # re-raises, so the ASGI server can log the traceback. Under uvicorn the
    # client still receives the 500 body; here the transport has to be told not
    # to turn that re-raise into a test failure.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestStatusMapping:
    @pytest.mark.parametrize(
        ("error", "expected"),
        [
            (ValidationError("x"), 400),
            (AuthenticationError("x"), 401),
            (AuthorizationError("x"), 403),
            (NotFoundError("x"), 404),
            (ConflictError("x"), 409),
            (DomainRuleError("x"), 422),
            (ExternalServiceError("x"), 502),
            (InfrastructureError("x"), 500),
            (GosError("x"), 500),
        ],
    )
    def test_each_error_maps_to_its_status(self, error: GosError, expected: int) -> None:
        assert status_for(error) == expected

    def test_a_subclass_inherits_its_parents_status(self) -> None:
        class ProjectNotFoundError(NotFoundError):
            code = "project_not_found"

        assert status_for(ProjectNotFoundError("x")) == 404


class TestClientErrors:
    async def test_the_response_is_a_problem_document(self, error_client: AsyncClient) -> None:
        response = await error_client.get("/not-found")

        assert response.status_code == 404
        assert response.headers["content-type"].startswith("application/problem+json")

    async def test_the_code_and_message_reach_the_caller(self, error_client: AsyncClient) -> None:
        body = (await error_client.get("/not-found")).json()

        assert body["code"] == "not_found"
        assert body["detail"] == "Project 7 does not exist."
        assert body["details"] == {"project_id": 7}

    async def test_every_response_carries_the_request_id(self, error_client: AsyncClient) -> None:
        """One string the user can quote and an operator can grep for."""
        response = await error_client.get("/forbidden")

        assert response.json()["request_id"] == response.headers["X-Request-ID"]


class TestServerErrors:
    async def test_internal_detail_does_not_leak_from_a_platform_error(
        self, error_client: AsyncClient
    ) -> None:
        response = await error_client.get("/infrastructure")
        body = response.json()

        assert response.status_code == 500
        assert body["code"] == "infrastructure_error"
        assert body["detail"] == "An unexpected error occurred."
        assert "db-primary.internal" not in response.text
        assert "gos_app" not in response.text

    async def test_an_unexpected_exception_becomes_a_generic_500(
        self, error_client: AsyncClient
    ) -> None:
        response = await error_client.get("/boom")

        assert response.status_code == 500
        assert response.json()["code"] == "internal_error"
        assert "secret internal detail" not in response.text


class TestRequestValidation:
    async def test_a_bad_payload_is_reported_field_by_field(
        self, error_client: AsyncClient
    ) -> None:
        response = await error_client.post("/payload", json={"count": "not a number"})
        body = response.json()

        assert response.status_code == 422
        assert body["code"] == "validation_error"
        assert body["details"]["errors"][0]["location"] == ["body", "count"]

    async def test_an_unknown_route_uses_the_same_shape(self, error_client: AsyncClient) -> None:
        response = await error_client.get("/nothing-here")

        assert response.status_code == 404
        assert response.json()["code"] == "not_found"
