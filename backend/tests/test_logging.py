from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager

import structlog

from backend.core.config import Settings
from backend.core.logging import configure_logging


class _CapturingHandler(logging.Handler):
    """Collect records rendered by the configured structlog formatter."""

    def __init__(self, formatter: logging.Formatter) -> None:
        """Install the formatter used by the configured root handler."""
        super().__init__()
        self.setFormatter(formatter)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Render one record into the captured lines."""
        self.lines.append(self.format(record))

    def events(self) -> list[dict[str, object]]:
        """Decode captured JSON lines into event dictionaries."""
        return [json.loads(line) for line in self.lines]


@contextmanager
def _capture_events(settings: Settings, *, service: str = "api") -> Iterator[_CapturingHandler]:
    """Configure logging and capture rendered events instead of stdout."""
    configure_logging(settings, service=service)
    root_logger = logging.getLogger()
    original_handlers = list(root_logger.handlers)
    formatter = original_handlers[0].formatter
    assert formatter is not None
    handler = _CapturingHandler(formatter)
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    try:
        yield handler
    finally:
        root_logger.handlers.clear()
        for original in original_handlers:
            root_logger.addHandler(original)


def _json_settings() -> Settings:
    """Build settings that render JSON so captured lines are decodable."""
    return Settings(_env_file=None, app_env="local", log_json=True)


def test_logging_adds_service_environment_pid_and_logger() -> None:
    """Emit structlog records with runtime identity fields."""
    with _capture_events(_json_settings(), service="test-service") as captured:
        structlog.get_logger("tests.logging.context").info("probe.event", answer=42)

    event = next(item for item in captured.events() if item["event"] == "probe.event")
    assert event["service"] == "test-service"
    assert event["environment"] == "local"
    assert event["pid"] == os.getpid()
    assert event["logger"] == "tests.logging.context"
    assert event["answer"] == 42


def test_logging_redacts_sensitive_keys() -> None:
    """Redact top-level sensitive keys and keep ordinary fields intact."""
    with _capture_events(_json_settings()) as captured:
        structlog.get_logger("tests.logging.redaction").info(
            "secret.event",
            password="hunter2",
            access_token="token-value",
            answer=42,
        )

    event = next(item for item in captured.events() if item["event"] == "secret.event")
    assert event["password"] == "[REDACTED]"
    assert event["access_token"] == "[REDACTED]"
    assert event["answer"] == 42
    assert "hunter2" not in captured.lines[0]
    assert "token-value" not in captured.lines[0]


def test_logging_enriches_foreign_stdlib_records() -> None:
    """Give third-party stdlib records the same context fields."""
    with _capture_events(_json_settings(), service="worker") as captured:
        logging.getLogger("tests.foreign").info("foreign.event")

    event = next(item for item in captured.events() if item["event"] == "foreign.event")
    assert event["service"] == "worker"
    assert event["environment"] == "local"
    assert event["pid"] == os.getpid()
    assert event["logger"] == "tests.foreign"
