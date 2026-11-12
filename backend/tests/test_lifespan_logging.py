from __future__ import annotations

from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from backend.core.config import Settings
from backend.main import lifespan
from tests.logging_helpers import LogRecorder


async def test_lifespan_logs_startup_and_shutdown(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log API startup and shutdown without touching the real broker."""
    recorder = LogRecorder()
    fake_module = SimpleNamespace(
        broker=SimpleNamespace(
            startup=AsyncMock(),
            shutdown=AsyncMock(),
        )
    )
    monkeypatch.setattr("backend.main.logger", recorder)
    monkeypatch.setattr("backend.main.importlib.import_module", lambda name: fake_module)
    app = cast(
        FastAPI,
        SimpleNamespace(
            state=SimpleNamespace(
                settings=settings,
                db=SimpleNamespace(dispose=AsyncMock()),
            )
        ),
    )

    async with lifespan(app):
        pass

    level, event, fields = recorder.calls[0]
    assert (level, event) == ("info", "app.startup")
    assert fields["environment"] == "local"
    assert fields["debug"] is False
    assert fields["docs_enabled"] is True
    assert fields["rate_limit_enabled"] is True
    assert ("info", "app.shutdown", {}) in recorder.calls
