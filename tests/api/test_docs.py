"""The API documentation must work with no internet access.

The platform is meant to run in air-gapped and egress-restricted environments.
A documentation page that silently renders blank there is a real outage of a
real surface, so the absence of external hosts is asserted rather than assumed.
"""

from __future__ import annotations

import re

import pytest
from httpx import AsyncClient

from gos.api.app import create_app
from gos.bootstrap import Platform
from gos.kernel.config import Settings

EXTERNAL_URL = re.compile(r"""https?://(?!localhost|127\.0\.0\.1)[^\s"']+""")


async def test_the_docs_page_is_served(client: AsyncClient) -> None:
    response = await client.get("/docs")

    assert response.status_code == 200
    assert "swagger-ui" in response.text


async def test_the_docs_page_loads_nothing_from_the_internet(client: AsyncClient) -> None:
    """The page that broke this open: a CDN script tag is the whole defect."""
    external = EXTERNAL_URL.findall((await client.get("/docs")).text)

    assert external == [], f"the docs page still reaches out to: {external}"


@pytest.mark.parametrize(
    "path",
    ["/static/swagger-ui-bundle.js", "/static/swagger-ui.css", "/static/favicon.svg"],
)
async def test_every_referenced_asset_is_actually_served(client: AsyncClient, path: str) -> None:
    """A local URL that 404s is no better than a CDN that is unreachable."""
    response = await client.get(path)

    assert response.status_code == 200
    assert int(response.headers["content-length"]) > 0


async def test_the_openapi_document_describes_the_platform(client: AsyncClient) -> None:
    document = (await client.get("/openapi.json")).json()

    assert document["info"]["title"] == "GOS Platform Kernel"
    assert "/health" in document["paths"]
    assert "/ready" in document["paths"]


async def test_documentation_can_be_switched_off(settings: Settings) -> None:
    """A deployment that disables docs must expose neither the page nor the schema."""
    disabled = settings.model_copy(
        update={"api": settings.api.model_copy(update={"docs_enabled": False})}
    )
    app = create_app(settings=disabled, platform=Platform(settings=disabled, modules=[]))

    async with app.router.lifespan_context(app):
        from httpx import ASGITransport

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            assert (await http.get("/docs")).status_code == 404
            assert (await http.get("/openapi.json")).status_code == 404
            assert (await http.get("/health")).status_code == 200
