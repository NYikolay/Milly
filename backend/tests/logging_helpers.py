from __future__ import annotations

from typing import Any


class LogRecorder:
    """Record structlog-style calls emitted through a module logger double."""

    def __init__(self) -> None:
        """Initialize an empty call log."""
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def info(self, event: str, **fields: Any) -> None:
        """Record an info call."""
        self.calls.append(("info", event, fields))

    def warning(self, event: str, **fields: Any) -> None:
        """Record a warning call."""
        self.calls.append(("warning", event, fields))

    def error(self, event: str, **fields: Any) -> None:
        """Record an error call."""
        self.calls.append(("error", event, fields))
