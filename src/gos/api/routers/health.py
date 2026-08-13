"""Health and readiness.

Two probes, because they answer different questions and a deployment needs both:

* **liveness** — is the process itself healthy? It checks nothing external, so a
  database outage never causes an orchestrator to kill and restart processes
  that are working fine.
* **readiness** — can this instance serve traffic right now? It checks the
  dependencies it cannot work without, so an instance with a broken database is
  taken out of rotation instead of returning errors.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field

from gos import __version__
from gos.kernel.config import Settings
from gos.platform.db.session import Database

router = APIRouter(tags=["platform"])


class LivenessResponse(BaseModel):
    status: Literal["alive"] = "alive"
    service: str
    version: str


class DependencyStatus(BaseModel):
    name: str
    healthy: bool


class ReadinessResponse(BaseModel):
    status: Literal["ready", "degraded"]
    dependencies: list[DependencyStatus] = Field(default_factory=list)


@router.get("/health", response_model=LivenessResponse, summary="Liveness probe")
async def health(request: Request) -> LivenessResponse:
    """Whether the process is running. Never touches a dependency.

    Reads the settings this application was built with rather than the cached
    process-wide ones, so an app constructed with injected configuration
    reports what it is actually running.
    """
    settings: Settings = request.app.state.settings
    return LivenessResponse(service=settings.app_name, version=__version__)


@router.get("/ready", response_model=ReadinessResponse, summary="Readiness probe")
async def ready(request: Request, response: Response) -> ReadinessResponse:
    """Whether this instance can serve traffic.

    Returns 503 when a required dependency is unreachable so that a load
    balancer stops routing to it, while still describing *which* dependency
    failed for whoever is debugging.
    """
    container = request.app.state.container
    dependencies: list[DependencyStatus] = []

    database = container.try_resolve(Database)
    if database is not None:
        dependencies.append(DependencyStatus(name="database", healthy=await database.ping()))

    all_healthy = all(dependency.healthy for dependency in dependencies)
    if not all_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if all_healthy else "degraded",
        dependencies=dependencies,
    )
