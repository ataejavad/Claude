"""Structured logging.

Observability is a platform capability, not a per-feature decision (Principle 9).
Every log record therefore carries the ambient request id, correlation id, actor
and tenant automatically — nothing has to remember to pass them — and a redaction
processor drops fields whose names look like credentials before they can reach a
sink (Standard 30).
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog
from structlog.types import EventDict, Processor

from gos.kernel.config import Settings
from gos.kernel.context import current_context

REDACTED = "***redacted***"

_SENSITIVE_KEY_PARTS: tuple[str, ...] = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "auth_header",
    "private_key",
    "credential",
    "session_id",
    "access_key",
)


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def redact_sensitive(_logger: Any, _name: str, event_dict: EventDict) -> EventDict:
    """Replace values whose key names suggest a credential.

    This is a safety net, not a licence to log secrets: the rule remains that
    sensitive values must never be passed to the logger in the first place.
    """
    for key, value in list(event_dict.items()):
        if _is_sensitive(key):
            event_dict[key] = REDACTED
        elif isinstance(value, dict):
            event_dict[key] = {k: (REDACTED if _is_sensitive(k) else v) for k, v in value.items()}
    return event_dict


def bind_request_context(_logger: Any, _name: str, event_dict: EventDict) -> EventDict:
    """Attach the ambient context to the record, if one is established."""
    ctx = current_context()
    if ctx is None:
        return event_dict

    event_dict.setdefault("request_id", ctx.request_id)
    event_dict.setdefault("correlation_id", ctx.correlation_id)
    event_dict.setdefault("actor_id", ctx.actor.id)
    event_dict.setdefault("actor_kind", ctx.actor.kind)
    if ctx.tenant_id is not None:
        event_dict.setdefault("tenant_id", str(ctx.tenant_id))
    return event_dict


def configure_logging(settings: Settings) -> None:
    """Install the logging pipeline. Call once, at startup."""
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, settings.log_level),
        force=True,
    )

    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
        bind_request_context,
        redact_sensitive,
    ]

    renderer: Processor = (
        structlog.processors.JSONRenderer()
        if settings.log_format == "json"
        else structlog.dev.ConsoleRenderer(colors=False)
    )

    structlog.configure(
        processors=[
            *shared,
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, settings.log_level)),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    logging.getLogger("uvicorn").setLevel(settings.log_level)
    logging.getLogger("uvicorn.error").setLevel(settings.log_level)

    # uvicorn's access log would duplicate the `http_request` record the request
    # middleware already emits — with less in it, and unstructured.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

    # SQLAlchemy logs every statement at INFO on `sqlalchemy.engine`, so raising
    # the platform to INFO would silently turn on SQL echo — and echo the bound
    # parameters with it, which is how credentials end up in logs. Statement
    # logging stays behind the explicit `database.echo` setting.
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """A logger bound to `name`, typically the module's ``__name__``."""
    return structlog.stdlib.get_logger(name)
