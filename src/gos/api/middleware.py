"""Request-scoped middleware.

`RequestContextMiddleware` is the entry point that establishes the ambient
context described in `kernel.context`. Every log line, event and audit record
produced while handling the request inherits its identifiers from here without
any handler passing them along.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from gos.kernel.context import Actor, RequestContext, reset_context, set_context
from gos.kernel.ids import new_id
from gos.kernel.logging import get_logger

logger = get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
CORRELATION_ID_HEADER = "X-Correlation-ID"

_UNAUTHENTICATED = Actor(id="anonymous", kind="user", display_name="Anonymous")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Establishes request id, correlation id and actor for the request.

    The correlation id is taken from the inbound header when a caller supplies
    one, so a request crossing several services keeps a single thread to follow;
    the request id is always minted here and is unique to this hop.

    The actor is anonymous at this stage. Authentication is a Phase 1 concern
    and will replace the actor before the route runs; nothing downstream needs
    to change when it does, because everything already reads the actor from the
    context rather than from the request.
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or new_id()
        correlation_id = request.headers.get(CORRELATION_ID_HEADER) or request_id

        context = RequestContext(
            request_id=request_id,
            correlation_id=correlation_id,
            actor=_UNAUTHENTICATED,
            tenant_id=None,
        )
        token = set_context(context)
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            # The exception handlers own the response body; this only records
            # the timing that the normal path would have recorded.
            logger.error(
                "http_request_failed",
                method=request.method,
                path=request.url.path,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                exc_info=True,
            )
            reset_context(token)
            raise

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers[REQUEST_ID_HEADER] = request_id
        response.headers[CORRELATION_ID_HEADER] = correlation_id

        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        reset_context(token)
        return response
