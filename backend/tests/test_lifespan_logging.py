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


async def test_lifespan_closes_bot_redis(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Close the shared bot Redis client when the application stops."""
    recorder = LogRecorder()
    fake_module = SimpleNamespace(
        broker=SimpleNamespace(
            startup=AsyncMock(),
            shutdown=AsyncMock(),
        )
    )
    monkeypatch.setattr("backend.main.logger", recorder)
    monkeypatch.setattr("backend.main.importlib.import_module", lambda name: fake_module)
    close = AsyncMock()
    state = SimpleNamespace(
        settings=settings,
        db=SimpleNamespace(dispose=AsyncMock()),
        bot_redis=SimpleNamespace(aclose=close),
    )
    app = cast(FastAPI, SimpleNamespace(state=state))

    async with lifespan(app):
        pass

    close.assert_awaited_once_with()


async def test_lifespan_releases_resources_when_broker_shutdown_fails(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Close Redis and dispose the database even when broker shutdown fails."""
    recorder = LogRecorder()
    fake_module = SimpleNamespace(
        broker=SimpleNamespace(
            startup=AsyncMock(),
            shutdown=AsyncMock(side_effect=RuntimeError("broker down")),
        )
    )
    monkeypatch.setattr("backend.main.logger", recorder)
    monkeypatch.setattr("backend.main.importlib.import_module", lambda name: fake_module)
    close = AsyncMock()
    dispose = AsyncMock()
    state = SimpleNamespace(
        settings=settings,
        db=SimpleNamespace(dispose=dispose),
        bot_redis=SimpleNamespace(aclose=close),
    )
    app = cast(FastAPI, SimpleNamespace(state=state))

    with pytest.raises(RuntimeError, match="broker down"):
        async with lifespan(app):
            pass

    close.assert_awaited_once_with()
    dispose.assert_awaited_once_with()
