from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import aiohttp
from aiogram.exceptions import TelegramAPIError

from src.services.backend_client import BackendApiError
from src.services.onboarding import TOPIC_SPECS, create_topics

TELEGRAM_ID = 123
CHAT_ID = 456


class FakeTelegramError(TelegramAPIError):
    """Telegram API error double for topic creation failures."""

    def __init__(self) -> None:
        """Build an error without a Telegram method."""
        super().__init__(method=None, message="topic failed")  # type: ignore[arg-type]


class FakeBot:
    """Bot double returning deterministic forum topics."""

    def __init__(self, failing: set[str] | None = None) -> None:
        """Store failing topic titles and initialize created topics."""
        self.failing = failing or set()
        self.created: list[tuple[int, str]] = []
        self._thread_id = 100

    async def create_forum_topic(self, *, chat_id: int, name: str) -> Any:
        """Create a fake topic or raise a Telegram error."""
        if name in self.failing:
            raise FakeTelegramError()
        self.created.append((chat_id, name))
        self._thread_id += 1
        return SimpleNamespace(message_thread_id=self._thread_id)


class FakeBackendClient:
    """Backend client double recording topic registrations."""

    def __init__(
        self,
        *,
        failing: set[str] | None = None,
        conflict: set[str] | None = None,
        timeout: set[str] | None = None,
    ) -> None:
        """Store failure sets and initialize recorded calls."""
        self.failing = failing or set()
        self.conflict = conflict or set()
        self.timeout = timeout or set()
        self.calls: list[dict[str, Any]] = []

    async def create_topic(self, telegram_id: int, **kwargs: Any) -> dict[str, Any]:
        """Record the registration and raise the prepared error."""
        self.calls.append({"telegram_id": telegram_id, **kwargs})
        name = kwargs["name"]
        if name in self.conflict:
            raise BackendApiError(
                status=409,
                code="conflict",
                message="Topic already exists",
                description="",
                request_id="req",
            )
        if name in self.timeout:
            raise TimeoutError("backend timed out")
        if name in self.failing:
            raise aiohttp.ClientError("backend failed")
        return {"id": len(self.calls)}


def test_topics_are_created_and_registered_in_fixed_order() -> None:
    """Create support, finance, reminder, tasks and register each thread."""
    bot = FakeBot()
    backend = FakeBackendClient()

    result = asyncio.run(
        create_topics(
            bot,  # type: ignore[arg-type]
            backend,  # type: ignore[arg-type]
            telegram_id=TELEGRAM_ID,
            chat_id=CHAT_ID,
        )
    )

    assert [spec.name for spec in TOPIC_SPECS] == [
        "support",
        "finance",
        "reminder",
        "tasks",
    ]
    assert [title for _, title in bot.created] == [
        "Поддержка",
        "Финансы",
        "Напоминания",
        "Задачи",
    ]
    assert [call["name"] for call in backend.calls] == [
        "support",
        "finance",
        "reminder",
        "tasks",
    ]
    assert all(call["chat_id"] == CHAT_ID for call in backend.calls)
    assert [call["message_thread_id"] for call in backend.calls] == [101, 102, 103, 104]
    assert result.failed == ()
    assert [spec.name for spec in result.created] == [
        "support",
        "finance",
        "reminder",
        "tasks",
    ]


def test_telegram_failure_does_not_stop_remaining_topics() -> None:
    """Continue after a Telegram error and report only the failed topic."""
    bot = FakeBot(failing={"Напоминания"})
    backend = FakeBackendClient()

    result = asyncio.run(
        create_topics(
            bot,  # type: ignore[arg-type]
            backend,  # type: ignore[arg-type]
            telegram_id=TELEGRAM_ID,
            chat_id=CHAT_ID,
        )
    )

    assert [title for _, title in bot.created] == ["Поддержка", "Финансы", "Задачи"]
    assert [spec.name for spec in result.failed] == ["reminder"]
    assert [spec.name for spec in result.created] == ["support", "finance", "tasks"]


def test_backend_conflict_is_treated_as_success() -> None:
    """Treat an already-registered topic as a successful setup."""
    bot = FakeBot()
    backend = FakeBackendClient(conflict={"finance"})

    result = asyncio.run(
        create_topics(
            bot,  # type: ignore[arg-type]
            backend,  # type: ignore[arg-type]
            telegram_id=TELEGRAM_ID,
            chat_id=CHAT_ID,
        )
    )

    assert result.failed == ()
    assert [spec.name for spec in result.created] == [
        "support",
        "finance",
        "reminder",
        "tasks",
    ]


def test_backend_failure_marks_topic_failed() -> None:
    """Report a topic whose backend registration failed for another reason."""
    bot = FakeBot()
    backend = FakeBackendClient(failing={"support"})

    result = asyncio.run(
        create_topics(
            bot,  # type: ignore[arg-type]
            backend,  # type: ignore[arg-type]
            telegram_id=TELEGRAM_ID,
            chat_id=CHAT_ID,
        )
    )

    assert [spec.name for spec in result.failed] == ["support"]
    assert [spec.name for spec in result.created] == ["finance", "reminder", "tasks"]


def test_backend_timeout_marks_topic_failed_and_continues() -> None:
    """Treat a backend timeout as a failure without aborting later topics."""
    bot = FakeBot()
    backend = FakeBackendClient(timeout={"reminder"})

    result = asyncio.run(
        create_topics(
            bot,  # type: ignore[arg-type]
            backend,  # type: ignore[arg-type]
            telegram_id=TELEGRAM_ID,
            chat_id=CHAT_ID,
        )
    )

    assert [spec.name for spec in result.failed] == ["reminder"]
    assert [spec.name for spec in result.created] == ["support", "finance", "tasks"]
    assert [call["name"] for call in backend.calls] == [
        "support",
        "finance",
        "reminder",
        "tasks",
    ]
