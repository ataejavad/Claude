"""Self-hosted API documentation.

FastAPI's built-in `/docs` fetches Swagger UI from `cdn.jsdelivr.net` and its
favicon from `fastapi.tiangolo.com`. That is convenient and wrong for this
platform, for three reasons:

* **It breaks where the platform is meant to run.** An air-gapped or
  egress-restricted deployment — normal in the enterprise settings this platform
  targets — renders a blank page. "The entire core must not become unavailable
  because one external service is unavailable" applies to the documentation
  surface too (Standard 44).
* **It is an undeclared third-party dependency.** Everyone who opens the API
  docs makes requests to two hosts nobody chose, on a page served from ours.
* **It is a supply-chain path.** A floating `@5` major-version range means the
  script executing in an authenticated operator's browser is whatever the CDN
  serves that day.

So the assets are vendored under `static/` and served from this application.
Updating them is a deliberate, reviewable commit — which is the point.

ReDoc is deliberately not offered. It is a second read-only renderer of the
same OpenAPI document, and vendoring another ~900 KB to have two ways to read
one file is not a trade worth making. `/openapi.json` remains available for any
tool that wants to render it differently.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"
STATIC_PATH = "/static"


def mount_docs(app: FastAPI, *, openapi_url: str) -> None:
    """Serve the vendored assets and the documentation page.

    Call only when documentation is enabled — a deployment that disables it
    should not be serving the assets either.
    """
    app.mount(STATIC_PATH, StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/docs", include_in_schema=False)
    async def swagger_ui() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=openapi_url,
            title=f"{app.title} — API",
            swagger_js_url=f"{STATIC_PATH}/swagger-ui-bundle.js",
            swagger_css_url=f"{STATIC_PATH}/swagger-ui.css",
            swagger_favicon_url=f"{STATIC_PATH}/favicon.svg",
        )
