from __future__ import annotations

import logging
import os
import sys

import structlog

from backend.core.config import Settings

SENSITIVE_LOG_KEYS = frozenset(
    {
        "access_token",
        "authorization",
        "bot_token",
        "chat_data",
        "cookie",
        "html",
        "init_data",
        "initdata",
        "password",
        "refresh_token",
        "secret",
        "set-cookie",
        "text",
        "token",
    }
)


def _runtime_context(service: str, environment: str) -> structlog.types.Processor:
    """Return a processor that adds service, environment, and pid."""

    def processor(
        logger: object,
        method_name: str,
        event_dict: structlog.types.EventDict,
    ) -> structlog.types.EventDict:
        """
        Add the runtime identity fields without overriding caller values.

        Purpose:
            Stamp every event with the process identity so API, worker, and
            scheduler logs stay distinguishable after collection.

        Args:
            logger: Bound logger or wrapper that emitted the event.
            method_name: Logging method name supplied by structlog.
            event_dict: Event fields to enrich in place.

        Returns:
            structlog.types.EventDict: The same mapping with missing
                ``service``, ``environment``, and ``pid`` fields added.

        Notes:
            - Fields already present in ``event_dict`` are preserved.
        """
        event_dict.setdefault("service", service)
        event_dict.setdefault("environment", environment)
        event_dict.setdefault("pid", os.getpid())
        return event_dict

    return processor


def redact_sensitive_values(
    logger: object,
    method_name: str,
    event_dict: structlog.types.EventDict,
) -> structlog.types.EventDict:
    """
    Replace top-level sensitive log values with a redaction marker.

    Purpose:
        Provide defense in depth by hiding values logged under well-known
        sensitive keys before rendering.

    Args:
        logger: Bound logger or wrapper that emitted the event.
        method_name: Logging method name supplied by structlog.
        event_dict: Event fields to redact in place.

    Returns:
        structlog.types.EventDict: The same mapping with sensitive top-level
            values replaced by ``"[REDACTED]"``.

    Notes:
        - Only top-level keys matching ``SENSITIVE_LOG_KEYS``
          (case-insensitive) are replaced.
        - Nested mappings are not traversed.
    """
    for key in list(event_dict):
        if key.lower() in SENSITIVE_LOG_KEYS:
            event_dict[key] = "[REDACTED]"
    return event_dict


def configure_logging(settings: Settings, *, service: str = "api") -> None:
    """
    Configure structlog and route stdlib logs through one stdout handler.

    Purpose:
        Install a single process-wide logging pipeline shared by the
        application, uvicorn, and third-party libraries.

    Args:
        settings: Application settings providing the log level, output format,
            and SQL echo flag.
        service: Service identity added to every event. Defaults to ``"api"``.

    Returns:
        None: This function configures global logging and returns nothing.

    Notes:
        - Repeated calls replace the previous configuration safely.
        - Every event carries ``service``, ``environment``, and ``pid`` fields;
          records produced through stdlib logging receive them as well.
        - Top-level values whose keys match ``SENSITIVE_LOG_KEYS`` are replaced
          with ``"[REDACTED]"``.
        - Uvicorn access logs are disabled because access logging is emitted by
          ``RequestContextMiddleware``.
        - When ``sql_echo`` is false, the SQLAlchemy engine logger is raised to
          ``WARNING`` so SQL statements are not logged.
    """
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        _runtime_context(service, settings.app_env),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        redact_sensitive_values,
    ]
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer()
        if settings.log_json
        else structlog.dev.ConsoleRenderer()
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=shared_processors,
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(settings.log_level.upper())

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True

    access_logger = logging.getLogger("uvicorn.access")
    access_logger.handlers.clear()
    access_logger.propagate = False
    access_logger.disabled = True

    if not settings.sql_echo:
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
