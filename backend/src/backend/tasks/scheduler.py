"""Configure the scheduler process and expose the scheduler for the Taskiq CLI."""

from __future__ import annotations

from backend.core.config import get_settings
from backend.core.logging import configure_logging
from backend.tasks.broker import scheduler
from backend.tasks.delivery import dispatch_task_reminders  # noqa: F401
from backend.tasks.generation import generate_task_series  # noqa: F401

settings = get_settings()
configure_logging(settings, service="scheduler")

__all__ = ["scheduler"]
