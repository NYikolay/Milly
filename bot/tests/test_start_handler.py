from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import aiohttp
from aiogram.types import InlineKeyboardMarkup, WebAppInfo

from src.handlers.start import cmd_start
from src.services.backend_client import BackendApiError


class FakeMessage:
    """Message double recording answers and exposing a Telegram user."""

    def __init__(self, first_name: str = "Иван") -> None:
        """Build a private-chat message with a deterministic user."""
        self.from_user = SimpleNamespace(
            id=123,
            is_bot=False,
            first_name=first_name,
            last_name="Петров",
            username="ivan",
            language_code="ru",
            is_premium=False,
            added_to_attachment_menu=None,
        )
        self.chat = SimpleNamespace(id=456, type="private")
        self.answers: list[tuple[str, InlineKeyboardMarkup | None]] = []

    async def answer(
        self,
        text: str,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> None:
        """Record an outgoing message."""
        self.answers.append((text, reply_markup))


class FakeBot:
    """Bot double returning deterministic topics and recording creation."""

    def __init__(self) -> None:
        """Initialize the created-topic log and thread counter."""
        self.created: list[str] = []
        self._thread_id = 100

    async def create_forum_topic(self, *, chat_id: int, name: str) -> Any:
        """Record a topic creation and return a forum topic."""
        self.created.append(name)
        self._thread_id += 1
        return SimpleNamespace(message_thread_id=self._thread_id)


class FakeBackendClient:
    """Backend client double for registration and topic calls."""

    def __init__(
        self,
        *,
        is_new: bool = True,
        registration_error: Exception | None = None,
        topic_errors: set[str] | None = None,
    ) -> None:
        """Store the prepared registration result and topic failures."""
        self.is_new = is_new
        self.registration_error = registration_error
        self.topic_errors = topic_errors or set()
        self.registration_calls: list[dict[str, Any]] = []
        self.topic_calls: list[dict[str, Any]] = []

    async def register_telegram_user(
        self,
        telegram_id: int,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Record registration and return the prepared result."""
        self.registration_calls.append({"telegram_id": telegram_id, **kwargs})
        if self.registration_error is not None:
            raise self.registration_error
        return {"is_new": self.is_new, "user": {"id": 7}}

    async def create_topic(self, telegram_id: int, **kwargs: Any) -> dict[str, Any]:
        """Record topic registration or raise a prepared error."""
        self.topic_calls.append({"telegram_id": telegram_id, **kwargs})
        if kwargs["name"] in self.topic_errors:
            raise aiohttp.ClientError("topic failed")
        return {"id": len(self.topic_calls)}


def run_start(
    message: FakeMessage,
    bot: FakeBot,
    backend: FakeBackendClient | None,
) -> None:
    """Run the handler with deterministic settings."""
    settings = SimpleNamespace(web_app_url="https://milly.example")
    asyncio.run(cmd_start(message, bot, settings, backend))  # type: ignore[arg-type]


def test_existing_user_gets_only_greeting() -> None:
    """Stop after the greeting when the backend reports an existing user."""
    message = FakeMessage()
    bot = FakeBot()
    backend = FakeBackendClient(is_new=False)

    run_start(message, bot, backend)

    assert message.answers == [("Привет Иван, я тут!", None)]
    assert bot.created == []
    assert backend.topic_calls == []


def test_new_user_warns_then_creates_topics_and_shows_button() -> None:
    """Send the warning before topics and finish with the Mini App button."""
    message = FakeMessage()
    bot = FakeBot()
    backend = FakeBackendClient(is_new=True)

    run_start(message, bot, backend)

    assert len(message.answers) == 2
    assert "разделю наш диалог на темы" in message.answers[0][0]
    assert message.answers[1][0].startswith("Готово")
    keyboard = message.answers[1][1]
    assert isinstance(keyboard, InlineKeyboardMarkup)
    button = keyboard.inline_keyboard[0][0]
    assert isinstance(button.web_app, WebAppInfo)
    assert button.web_app.url == "https://milly.example"
    assert bot.created == ["Поддержка", "Финансы", "Напоминания", "Задачи"]
    assert [call["name"] for call in backend.topic_calls] == [
        "support",
        "finance",
        "reminder",
        "tasks",
    ]
    assert [call["message_thread_id"] for call in backend.topic_calls] == [
        101,
        102,
        103,
        104,
    ]


def test_first_name_is_html_escaped() -> None:
    """Escape user text for the default HTML parse mode."""
    message = FakeMessage(first_name="<Иван>")
    backend = FakeBackendClient(is_new=False)

    run_start(message, FakeBot(), backend)

    assert message.answers == [("Привет &lt;Иван&gt;, я тут!", None)]


def test_registration_error_creates_no_topics() -> None:
    """Stop with a safe message when backend registration fails."""
    message = FakeMessage()
    bot = FakeBot()
    backend = FakeBackendClient(
        registration_error=BackendApiError(
            status=500,
            code="internal_error",
            message="Internal error",
            description="",
            request_id="req",
        )
    )

    run_start(message, bot, backend)

    assert message.answers == [
        ("Не удалось завершить регистрацию. Попробуй ещё раз позже.", None)
    ]
    assert bot.created == []


def test_registration_timeout_creates_no_topics() -> None:
    """Stop with a safe message when backend registration times out."""
    message = FakeMessage()
    bot = FakeBot()
    backend = FakeBackendClient(registration_error=TimeoutError("timed out"))

    run_start(message, bot, backend)

    assert message.answers == [
        ("Не удалось завершить регистрацию. Попробуй ещё раз позже.", None)
    ]
    assert bot.created == []


def test_missing_backend_client_is_safe() -> None:
    """Reply with a service message instead of failing handler injection."""
    message = FakeMessage()

    run_start(message, FakeBot(), None)

    assert message.answers == [
        ("Сервис регистрации временно недоступен. Попробуй позже.", None)
    ]


def test_malformed_registration_response_is_safe() -> None:
    """Treat a malformed client response as a failed registration."""
    message = FakeMessage()
    backend = FakeBackendClient(registration_error=ValueError("bad response"))

    run_start(message, FakeBot(), backend)

    assert message.answers == [
        ("Не удалось завершить регистрацию. Попробуй ещё раз позже.", None)
    ]


def test_topic_failure_still_sends_final_button() -> None:
    """Warn about a failed topic and still show the Mini App button."""
    message = FakeMessage()
    bot = FakeBot()
    backend = FakeBackendClient(is_new=True, topic_errors={"support"})

    run_start(message, bot, backend)

    assert len(message.answers) == 3
    assert "Некоторые темы не удалось создать" in message.answers[1][0]
    assert message.answers[2][1] is not None
