"""The FastAPI application factory.

A factory rather than a module-level `app` object, so that tests can build an
application against a test container without the import itself connecting to a
database.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from gos import __version__
from gos.api.docs import mount_docs
from gos.api.errors import register_exception_handlers
from gos.api.middleware import RequestContextMiddleware
from gos.api.routers import health
from gos.bootstrap import Platform, configure
from gos.kernel.config import Settings

API_PREFIX = "/api/v1"
"""Every public route is versioned (Standard 20). v1 is additive-only from here."""

OPENAPI_URL = "/openapi.json"


def create_app(*, settings: Settings | None = None, platform: Platform | None = None) -> FastAPI:
    """Build the ASGI application."""
    settings = configure(settings)
    platform = platform or Platform(settings=settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await platform.start()
        # Modules are started, so their routers exist and their capabilities are
        # bound. Anything registered after this point would be invisible to the
        # already-built OpenAPI schema.
        try:
            yield
        finally:
            await platform.stop()

    app = FastAPI(
        title="GOS Platform Kernel",
        version=__version__,
        description=(
            "Metadata-driven, API-first, event-driven platform runtime. "
            "Every capability is reachable through this API — UI, mobile, "
            "external systems and AI agents are all clients of it."
        ),
        lifespan=lifespan,
        root_path=settings.api.root_path,
        # The built-in docs routes are off: they load Swagger UI from a public
        # CDN. `api/docs.py` serves an equivalent page from vendored assets.
        docs_url=None,
        redoc_url=None,
        openapi_url=OPENAPI_URL if settings.api.docs_enabled else None,
    )

    app.state.platform = platform
    app.state.container = platform.container
    app.state.settings = settings

    # Order matters: the context middleware is added last so it runs first, and
    # everything inside it — including the exception handlers — sees the request
    # id it established.
    if settings.api.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.api.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID", "X-Correlation-ID"],
        )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)

    if settings.api.docs_enabled:
        mount_docs(app, openapi_url=OPENAPI_URL)

    # Probes stay off the versioned prefix: they are operational endpoints for
    # orchestrators, not part of the public API contract.
    app.include_router(health.router)

    for router in platform.modules.routers():
        app.include_router(router, prefix=API_PREFIX)

    return app
