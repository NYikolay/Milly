from __future__ import annotations

import structlog
from taskiq import TaskiqEvents, TaskiqState

from backend.core.config import get_settings
from backend.core.logging import configure_logging
from backend.db.session import Database
from backend.tasks.broker import broker, scheduler  # noqa: F401
from backend.tasks.delivery import dispatch_task_reminders  # noqa: F401
from backend.tasks.generation import generate_task_series  # noqa: F401
from backend.tasks.materialization import (  # noqa: F401
    materialize_due_occurrence_reminders,
    materialize_outdated_occurrences,
)

settings = get_settings()
configure_logging(settings, service="worker")

logger = structlog.get_logger(__name__)


@broker.on_event(TaskiqEvents.WORKER_STARTUP)
async def startup(state: TaskiqState) -> None:
    """
    Log worker startup and create the worker database engine.

    Purpose:
        Store a process-wide ``Database`` on the broker state so task
        dependencies can open sessions without creating their own engines, and
        emit ``worker.startup`` with the environment.

    Args:
        state: Worker state populated by taskiq on startup.

    Returns:
        None: This coroutine logs ``worker.startup`` and assigns the database.

    Notes:
        - ``worker.startup`` carries the ``environment`` field.
        - Engine creation is lazy; no database connection is opened here.
        - The database is disposed by the matching shutdown event.
    """
    logger.info("worker.startup", environment=settings.app_env)
    state.db = Database(settings)


@broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
async def shutdown(state: TaskiqState) -> None:
    """
    Log worker shutdown and dispose the worker database engine.

    Purpose:
        Emit ``worker.shutdown`` and release pooled database connections when
        the worker stops.

    Args:
        state: Worker state containing the database created on startup.

    Returns:
        None: This coroutine returns after the pool is disposed.

    Notes:
        - Assumes the startup event ran and populated ``state.db``.
    """
    logger.info("worker.shutdown")
    await state.db.dispose()
