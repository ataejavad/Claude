"""Mapping the error taxonomy onto HTTP.

The domain raises `NotFoundError`; it has no opinion about 404, and should not.
This module is the one place that holds that opinion, so the status-code policy
is uniform across every endpoint and reviewable in one screen.

Responses follow RFC 9457 (`application/problem+json`) with two additions the
platform needs operationally: the stable `code` from the error taxonomy, and the
`request_id`, so a user can quote one string and have it found in the logs.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from gos.kernel.context import current_context
from gos.kernel.errors import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    ConflictError,
    DomainRuleError,
    ExecutionError,
    ExternalServiceError,
    GosError,
    InfrastructureError,
    NotFoundError,
    NotImplementedCapabilityError,
    RateLimitError,
    ValidationError,
)
from gos.kernel.logging import get_logger

logger = get_logger(__name__)

STATUS_BY_ERROR: dict[type[GosError], int] = {
    ValidationError: status.HTTP_400_BAD_REQUEST,
    AuthenticationError: status.HTTP_401_UNAUTHORIZED,
    AuthorizationError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    DomainRuleError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    RateLimitError: status.HTTP_429_TOO_MANY_REQUESTS,
    ConfigurationError: status.HTTP_500_INTERNAL_SERVER_ERROR,
    InfrastructureError: status.HTTP_500_INTERNAL_SERVER_ERROR,
    NotImplementedCapabilityError: status.HTTP_501_NOT_IMPLEMENTED,
    ExecutionError: status.HTTP_502_BAD_GATEWAY,
    ExternalServiceError: status.HTTP_502_BAD_GATEWAY,
}

GENERIC_MESSAGE = "An unexpected error occurred."


def status_for(error: GosError) -> int:
    """The HTTP status for `error`, walking the MRO so subclasses inherit one."""
    for error_type in type(error).__mro__:
        if error_type in STATUS_BY_ERROR:
            return STATUS_BY_ERROR[error_type]
    return status.HTTP_500_INTERNAL_SERVER_ERROR


def problem(
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build an RFC 9457 problem response."""
    ctx = current_context()
    body: dict[str, Any] = {
        "type": f"https://errors.gos.platform/{code}",
        "title": code.replace("_", " ").title(),
        "status": status_code,
        "code": code,
        "detail": message,
    }
    if details:
        body["details"] = details
    if ctx is not None:
        body["request_id"] = ctx.request_id

    return JSONResponse(
        status_code=status_code,
        content=body,
        media_type="application/problem+json",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Install the handlers. Called once by the application factory."""

    @app.exception_handler(GosError)
    async def handle_gos_error(_request: Request, exc: GosError) -> JSONResponse:
        status_code = status_for(exc)

        if status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            # Server-side: the cause is ours, so log it with the traceback and
            # tell the caller nothing about our internals (Standard 29).
            logger.error(
                "request_failed",
                error_code=exc.code,
                error_message=exc.message,
                status_code=status_code,
                exc_info=exc,
            )
            return problem(
                status_code=status_code,
                code=exc.code,
                message=GENERIC_MESSAGE,
            )

        logger.info(
            "request_rejected",
            error_code=exc.code,
            error_message=exc.message,
            status_code=status_code,
        )
        return problem(
            status_code=status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return problem(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="validation_error",
            message="The request payload failed validation.",
            details={"errors": _serialisable_errors(exc)},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem(
            status_code=exc.status_code,
            code=_code_for_status(exc.status_code),
            message=str(exc.detail),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
        # Anything reaching here is a bug rather than a handled condition.
        logger.error("unhandled_exception", error=str(exc), exc_info=exc)
        return problem(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="internal_error",
            message=GENERIC_MESSAGE,
        )


def _serialisable_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    """Pydantic error details, stripped of the unserialisable input echo."""
    return [
        {
            "location": list(error.get("loc", ())),
            "message": error.get("msg", ""),
            "type": error.get("type", ""),
        }
        for error in exc.errors()
    ]


def _code_for_status(status_code: int) -> str:
    return {
        400: "bad_request",
        401: "authentication_error",
        403: "authorization_error",
        404: "not_found",
        405: "method_not_allowed",
        409: "conflict",
        429: "rate_limited",
    }.get(status_code, "internal_error" if status_code >= 500 else "request_error")
