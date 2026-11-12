from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from taskiq import TaskiqScheduler

from backend.core.config import Settings
from tests.logging_helpers import LogRecorder


def _import_worker(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Import the worker module with deterministic settings."""
    settings = Settings(_env_file=None, app_env="staging")
    monkeypatch.setattr("backend.core.config.get_settings", lambda: settings)
    import backend.tasks.worker as worker

    return worker


async def test_worker_logs_startup_and_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    """Log worker startup and shutdown events."""
    recorder = LogRecorder()
    worker = _import_worker(monkeypatch)
    monkeypatch.setattr(worker, "settings", Settings(_env_file=None, app_env="staging"))
    monkeypatch.setattr(worker, "logger", recorder)
    state = SimpleNamespace()

    await worker.startup(state)
    await worker.shutdown(state)

    assert ("info", "worker.startup", {"environment": "staging"}) in recorder.calls
    assert ("info", "worker.shutdown", {}) in recorder.calls


def test_scheduler_entrypoint_exports_scheduler(monkeypatch: pytest.MonkeyPatch) -> None:
    """Expose the scheduler through the scheduler-labeled entrypoint."""
    settings = Settings(_env_file=None, app_env="staging")
    monkeypatch.setattr("backend.core.config.get_settings", lambda: settings)
    import backend.tasks.scheduler as scheduler_module

    assert isinstance(scheduler_module.scheduler, TaskiqScheduler)
