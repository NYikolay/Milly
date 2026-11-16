# Bot `/start` Onboarding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `/start` register the user through the backend, greet existing users, and for new users create four Telegram topics, register them in the backend, and show a Mini App button.

**Architecture:** The handler calls `BackendClient.register_telegram_user`; existing users stop at a greeting. New users get a warning, then `create_topics` creates `tasks`, `reminder`, `finance`, `support` through aiogram and registers each through `POST /topics`. A final message carries a `WebAppInfo` inline button. `ServicesMiddleware` always injects `settings` and an optional backend client.

**Tech Stack:** Python 3.11+ (container 3.14), aiogram 3.31.x, aiohttp, pydantic-settings, pytest, Redis FSM storage.

**Spec:** `docs/superpowers/specs/2026-11-16-bot-start-onboarding-design.md`

**Backend contract:** `/home/nyikolay/Projects/Milly/backend/docs/superpowers/specs/2026-11-16-bot-start-registration-design.md` — implement the backend plan first.

## Global Constraints

- Do not add runtime or dev dependencies.
- Imports use `from src...`; never `from core...` or `from services...`.
- `WEB_APP_URL` is required and must be a valid `http(s)` URL; trailing slash is stripped.
- Backend config (`BACKEND_API_BASE_URL` + `BACKEND_HMAC_SECRET`) remains optional at startup, but `/start` reports a safe message when the client is absent.
- Topic order and names are fixed: `tasks/Задачи`, `reminder/Напоминания`, `finance/Финансы`, `support/Поддержка`.
- `workspaces` is never created.
- Existing users receive only `Привет {first_name}, я тут!`; no topics, no Mini App button.
- New users receive exactly one warning before the first `createForumTopic` call, then four topics, then the final button.
- User text is HTML-escaped because the default parse mode is HTML.
- `message_thread_id` from `createForumTopic` is passed to `POST /topics`.
- A backend `409` during topic registration is treated as success.
- Topic/backend failures are logged and do not crash the handler; the final Mini App button is still sent.
- No secrets, HMAC signatures, or registration bodies are logged.
- Async tests use `asyncio.run(...)`; `pytest-asyncio` is not installed.
- Final verification: `.venv/bin/python -m pytest`, `pre-commit run --all-files` (or `pre-commit run --files ...` while files are untracked).

## Review Focus

- Existing user: exactly one greeting message; zero `createForumTopic` and `createTopic` calls.
- New user: the warning is sent before the first topic is created, and topics are created in the exact order.
- Each `POST /topics` carries the matching backend name, `chat_id`, and `message_thread_id`.
- Repeated `/start` does not create duplicate topics because the existing-user branch stops first.
- A `409` from `POST /topics` is not reported as a failure.
- A Telegram failure on one topic does not prevent the remaining topics or the final button.
- A backend registration failure (including a timeout) creates no topics and
  sends a safe retry message.
- `first_name` containing HTML is escaped in the greeting.
- The final message carries `InlineKeyboardMarkup` with `WebAppInfo(url=settings.web_app_url)`.
- Missing backend config injects `backend_client=None` and does not break handler injection.

---

### Task 1: Validate `WEB_APP_URL` and fix test defaults

**Files:**
- Modify: `src/core/config.py`
- Modify: `tests/conftest.py`
- Modify: `tests/test_config.py`
- Modify: `.env.example`
- Modify: `AGENTS.md`

**Interfaces:**
- Produces: `Settings.web_app_url` is stripped of surrounding whitespace and trailing `/`, and must start with `http://` or `https://`.
- Produces: test `make_settings` defaults include `web_app_url="https://example.com"`.

- [ ] **Step 1: Write the failing config tests**

Add to `tests/test_config.py`:

```python
def test_web_app_url_strips_trailing_slash() -> None:
    settings = make_settings(web_app_url="https://milly.example/")

    assert settings.web_app_url == "https://milly.example"


def test_web_app_url_must_have_http_scheme() -> None:
    with pytest.raises(ValidationError, match="WEB_APP_URL"):
        make_settings(web_app_url="milly.example")


def test_web_app_url_is_required() -> None:
    with pytest.raises(ValidationError, match="web_app_url"):
        Settings(_env_file=None, bot_token="42:TEST")
```

Update the local `make_settings` helper in `tests/test_config.py`:

```python
def make_settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        bot_token="42:TEST",
        web_app_url="https://example.com",
        **overrides,
    )
```

Update `test_settings_are_loaded_from_environment` to set
`monkeypatch.setenv("WEB_APP_URL", "https://env.example.com")` and assert
`settings.web_app_url == "https://env.example.com"`.

Update `test_redis_url_is_loaded_from_environment` to pass
`web_app_url="https://example.com"` to `Settings(...)`.

- [ ] **Step 2: Run the config tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_config.py -q`

Expected: FAIL because `WEB_APP_URL` is not validated and the required-field
tests currently pass an invalid value only through `make_settings`.

- [ ] **Step 3: Implement the `WEB_APP_URL` validators**

In `src/core/config.py`, add after the webhook validators:

```python
@field_validator("web_app_url", mode="before")
@classmethod
def normalize_web_app_url(cls, value: object) -> object:
    """
    Normalize the Mini App URL.

    Purpose:
        Trim surrounding whitespace and remove a trailing slash before
        validation and use in ``WebAppInfo``.

    Args:
        value: Raw field value to normalize.

    Returns:
        object: The normalized string when ``value`` is a string, otherwise
            the value unchanged.
    """
    if isinstance(value, str):
        return value.strip().rstrip("/")
    return value


@field_validator("web_app_url")
@classmethod
def validate_web_app_url(cls, value: str) -> str:
    """
    Validate the Mini App URL scheme.

    Purpose:
        Ensure the inline Web App button receives a usable HTTP(S) URL.

    Args:
        value: Mini App URL to validate.

    Returns:
        str: The validated URL.

    Raises:
        ValueError: If the URL does not start with ``http://`` or
            ``https://``.
    """
    if not value.startswith(("http://", "https://")):
        raise ValueError("WEB_APP_URL must be a valid HTTP(S) URL")
    return value
```

- [ ] **Step 4: Update the shared test fixture**

In `tests/conftest.py`, add `"WEB_APP_URL"` to `_ENV_VARS` and change the
factory to:

```python
def factory(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        bot_token="42:TEST",
        web_app_url="https://example.com",
        **overrides,
    )
```

- [ ] **Step 5: Update `.env.example` and `AGENTS.md`**

Set a valid placeholder in `.env.example`:

```dotenv
WEB_APP_URL=https://milly.example
```

In `AGENTS.md`:

- add `WEB_APP_URL` to the config table with rules
  `обязательна; http(s); trailing / отбрасывается`;
- mention that backend URL/secret remain optional but are required for
  `/start` registration.

- [ ] **Step 6: Run the config tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_config.py -q`

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/core/config.py tests/conftest.py tests/test_config.py \
  .env.example AGENTS.md
git commit -m "fix: validate and default the Mini App URL"
```

---

### Task 2: Add backend client methods for registration and topics

**Files:**
- Modify: `src/services/backend_client.py`
- Modify: `tests/test_backend_client.py`

**Interfaces:**
- Produces:
  - `BackendClient.register_telegram_user(telegram_id: int, *, first_name: str, last_name: str | None = None, username: str | None = None, language_code: str | None = None, is_premium: bool = False, is_bot: bool = False, added_to_attachment_menu: bool | None = None, allows_write_to_pm: bool | None = None, photo_url: str | None = None) -> dict[str, Any]`.
  - `BackendClient.create_topic(telegram_id: int, *, name: str, chat_id: int, message_thread_id: int, icon_color: int | None = None, icon_custom_emoji_id: str | None = None) -> dict[str, Any]`.
- Both methods call the existing `request(...)` and raise `ValueError` for a non-object JSON response.

- [ ] **Step 1: Write the failing client tests**

Add to `tests/test_backend_client.py`:

```python
def test_register_telegram_user_posts_profile() -> None:
    fake_session = FakeSession(FakeResponse(200, {"is_new": True}))
    client = make_client(fake_session)

    result = asyncio.run(
        client.register_telegram_user(
            123,
            first_name="Иван",
            last_name="Петров",
            username="ivan",
            language_code="ru",
            is_premium=True,
            is_bot=False,
            added_to_attachment_menu=True,
            allows_write_to_pm=None,
            photo_url=None,
        ),
    )

    assert result == {"is_new": True}
    method, url, kwargs = fake_session.calls[0]
    assert method == "POST"
    assert isinstance(url, URL)
    assert url.path == "/api/v1/bot/registrations"
    assert kwargs["data"] == (
        '{"first_name":"Иван","last_name":"Петров","username":"ivan",'
        '"language_code":"ru","is_premium":true,"is_bot":false,'
        '"added_to_attachment_menu":true,"allows_write_to_pm":null,'
        '"photo_url":null}'
    ).encode("utf-8")
    headers = kwargs["headers"]
    assert isinstance(headers, dict)
    canonical = build_canonical_string(
        method="POST",
        raw_path=url.raw_path,
        raw_query=url.raw_query_string,
        telegram_id=123,
        timestamp=TIMESTAMP,
        nonce=NONCE,
        body_sha256=hashlib.sha256(kwargs["data"]).hexdigest(),
    )
    assert headers["X-Bot-Signature"] == f"v1={build_signature(SECRET, canonical)}"


def test_create_topic_posts_thread_metadata() -> None:
    fake_session = FakeSession(FakeResponse(201, {"id": 1}))
    client = make_client(fake_session)

    result = asyncio.run(
        client.create_topic(
            123,
            name="tasks",
            chat_id=456,
            message_thread_id=789,
            icon_color=None,
            icon_custom_emoji_id=None,
        ),
    )

    assert result == {"id": 1}
    method, url, kwargs = fake_session.calls[0]
    assert method == "POST"
    assert isinstance(url, URL)
    assert url.path == "/api/v1/topics"
    assert kwargs["data"] == (
        '{"name":"tasks","chat_id":456,"message_thread_id":789,'
        '"icon_color":null,"icon_custom_emoji_id":null}'
    ).encode("utf-8")


def test_register_telegram_user_rejects_non_object_response() -> None:
    fake_session = FakeSession(FakeResponse(200, []))
    client = make_client(fake_session)

    with pytest.raises(ValueError, match="registration response"):
        asyncio.run(client.register_telegram_user(123, first_name="Иван"))


def test_register_telegram_user_rejects_missing_is_new() -> None:
    fake_session = FakeSession(FakeResponse(200, {"user": {"id": 7}}))
    client = make_client(fake_session)

    with pytest.raises(ValueError, match="registration response"):
        asyncio.run(client.register_telegram_user(123, first_name="Иван"))
```

- [ ] **Step 2: Run the client tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_backend_client.py -q`

Expected: FAIL with `AttributeError` for the missing methods.

- [ ] **Step 3: Implement the methods**

Add after `whoami` in `src/services/backend_client.py`:

```python
    async def register_telegram_user(
        self,
        telegram_id: int,
        *,
        first_name: str,
        last_name: str | None = None,
        username: str | None = None,
        language_code: str | None = None,
        is_premium: bool = False,
        is_bot: bool = False,
        added_to_attachment_menu: bool | None = None,
        allows_write_to_pm: bool | None = None,
        photo_url: str | None = None,
    ) -> dict[str, Any]:
        """
        Register the Telegram user through the bot-only backend route.

        Purpose:
            Create the user/profile on first ``/start`` or learn that the
            identity already exists, using the signed Telegram id.

        Args:
            telegram_id: Telegram user identifier used for HMAC signing.
            first_name: Telegram first name.
            last_name: Optional Telegram last name.
            username: Optional Telegram username.
            language_code: Optional Telegram language code.
            is_premium: Telegram Premium flag.
            is_bot: Telegram bot flag.
            added_to_attachment_menu: Optional attachment-menu flag.
            allows_write_to_pm: Optional messaging permission.
            photo_url: Optional profile photo URL.

        Returns:
            dict[str, Any]: Parsed registration response with ``is_new`` and
                the user payload.

        Raises:
            ValueError: If the backend returns a non-object JSON payload.
            BackendApiError: If the backend returns a non-2xx response.
            aiohttp.ClientError: If the HTTP request fails at the transport
                level.
        """
        result = await self.request(
            "POST",
            "/bot/registrations",
            telegram_id=telegram_id,
            json_body={
                "first_name": first_name,
                "last_name": last_name,
                "username": username,
                "language_code": language_code,
                "is_premium": is_premium,
                "is_bot": is_bot,
                "added_to_attachment_menu": added_to_attachment_menu,
                "allows_write_to_pm": allows_write_to_pm,
                "photo_url": photo_url,
            },
        )
        if not isinstance(result, dict) or not isinstance(result.get("is_new"), bool):
            raise ValueError("Unexpected bot registration response")
        return result

    async def create_topic(
        self,
        telegram_id: int,
        *,
        name: str,
        chat_id: int,
        message_thread_id: int,
        icon_color: int | None = None,
        icon_custom_emoji_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Register a Telegram forum topic in the backend.

        Purpose:
            Persist the topic identifiers after the bot creates the topic in
            Telegram.

        Args:
            telegram_id: Telegram user identifier used for HMAC signing.
            name: Fixed backend topic name.
            chat_id: Telegram chat identifier.
            message_thread_id: Telegram forum topic identifier.
            icon_color: Optional Bot API icon color.
            icon_custom_emoji_id: Optional custom-emoji identifier.

        Returns:
            dict[str, Any]: Parsed topic response.

        Raises:
            ValueError: If the backend returns a non-object JSON payload.
            BackendApiError: If the backend returns a non-2xx response.
            aiohttp.ClientError: If the HTTP request fails at the transport
                level.
        """
        result = await self.request(
            "POST",
            "/topics",
            telegram_id=telegram_id,
            json_body={
                "name": name,
                "chat_id": chat_id,
                "message_thread_id": message_thread_id,
                "icon_color": icon_color,
                "icon_custom_emoji_id": icon_custom_emoji_id,
            },
        )
        if not isinstance(result, dict):
            raise ValueError("Unexpected topic response")
        return result
```

- [ ] **Step 4: Run the client tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_backend_client.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/services/backend_client.py tests/test_backend_client.py
git commit -m "feat: add bot registration and topic client methods"
```

---

### Task 3: Add the onboarding topic orchestrator

**Files:**
- Create: `src/services/onboarding.py`
- Create: `tests/test_onboarding.py`

**Interfaces:**
- Produces:
  - `TopicSpec(name: str, title: str)`.
  - `TOPIC_SPECS: tuple[TopicSpec, ...]` in the fixed order.
  - `TopicsSetupResult(created: tuple[TopicSpec, ...], failed: tuple[TopicSpec, ...])`.
  - `create_topics(bot: Bot, backend_client: BackendClient, *, telegram_id: int, chat_id: int) -> TopicsSetupResult`.

- [ ] **Step 1: Write the failing onboarding tests**

Create `tests/test_onboarding.py`:

```python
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
    ) -> None:
        """Store failure sets and initialize recorded calls."""
        self.failing = failing or set()
        self.conflict = conflict or set()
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
        if name in self.failing:
            raise aiohttp.ClientError("backend failed")
        return {"id": len(self.calls)}


def test_topics_are_created_and_registered_in_fixed_order() -> None:
    """Create tasks, reminder, finance, support and register each thread."""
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
        "tasks",
        "reminder",
        "finance",
        "support",
    ]
    assert [title for _, title in bot.created] == [
        "Задачи",
        "Напоминания",
        "Финансы",
        "Поддержка",
    ]
    assert [call["name"] for call in backend.calls] == [
        "tasks",
        "reminder",
        "finance",
        "support",
    ]
    assert all(call["chat_id"] == CHAT_ID for call in backend.calls)
    assert [call["message_thread_id"] for call in backend.calls] == [101, 102, 103, 104]
    assert result.failed == ()
    assert [spec.name for spec in result.created] == [
        "tasks",
        "reminder",
        "finance",
        "support",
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

    assert [title for _, title in bot.created] == ["Задачи", "Финансы", "Поддержка"]
    assert [spec.name for spec in result.failed] == ["reminder"]
    assert [spec.name for spec in result.created] == ["tasks", "finance", "support"]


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
        "tasks",
        "reminder",
        "finance",
        "support",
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
    assert [spec.name for spec in result.created] == ["tasks", "reminder", "finance"]
```

- [ ] **Step 2: Run the onboarding tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_onboarding.py -q`

Expected: FAIL with missing `src.services.onboarding`.

- [ ] **Step 3: Implement the orchestrator**

Create `src/services/onboarding.py`:

```python
"""Onboarding topic creation and backend registration."""

from __future__ import annotations

from dataclasses import dataclass

import aiohttp
import structlog
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from src.services.backend_client import BackendApiError, BackendClient

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class TopicSpec:
    """One onboarding topic with its backend name and Telegram title."""

    name: str
    title: str


TOPIC_SPECS: tuple[TopicSpec, ...] = (
    TopicSpec(name="tasks", title="Задачи"),
    TopicSpec(name="reminder", title="Напоминания"),
    TopicSpec(name="finance", title="Финансы"),
    TopicSpec(name="support", title="Поддержка"),
)


@dataclass(frozen=True)
class TopicsSetupResult:
    """Created and failed onboarding topics."""

    created: tuple[TopicSpec, ...]
    failed: tuple[TopicSpec, ...]


async def create_topics(
    bot: Bot,
    backend_client: BackendClient,
    *,
    telegram_id: int,
    chat_id: int,
) -> TopicsSetupResult:
    """
    Create the four Telegram topics and register them in the backend.

    Purpose:
        Keep Telegram topic creation and backend registration out of the
        ``/start`` handler while reporting partial failures.

    Args:
        bot: aiogram bot used to create forum topics.
        backend_client: Signed backend client used to register each topic.
        telegram_id: Telegram user identifier used for HMAC signing.
        chat_id: Chat where the topics are created.

    Returns:
        TopicsSetupResult: Successfully created/registered topics and failed
            topics.

    Notes:
        - Topics are processed in ``TOPIC_SPECS`` order.
        - A Telegram failure, a backend timeout, or a non-409 backend failure
          skips the topic but does not stop the remaining topics.
        - A backend ``409`` means the topic is already registered and counts as
          success.
        - No user-facing messages are sent here.
        - Logs contain topic names and error types, never secrets or bodies.
    """
    created: list[TopicSpec] = []
    failed: list[TopicSpec] = []

    for spec in TOPIC_SPECS:
        try:
            topic = await bot.create_forum_topic(
                chat_id=chat_id,
                name=spec.title,
            )
        except TelegramAPIError as error:
            logger.warning(
                "bot.onboarding.topic_create_failed",
                topic=spec.name,
                error=type(error).__name__,
            )
            failed.append(spec)
            continue

        try:
            await backend_client.create_topic(
                telegram_id,
                name=spec.name,
                chat_id=chat_id,
                message_thread_id=topic.message_thread_id,
            )
        except BackendApiError as error:
            if error.status == 409:
                logger.info(
                    "bot.onboarding.topic_already_registered",
                    topic=spec.name,
                )
                created.append(spec)
                continue
            logger.warning(
                "bot.onboarding.topic_register_failed",
                topic=spec.name,
                status=error.status,
                error=error.code,
            )
            failed.append(spec)
            continue
        except (aiohttp.ClientError, TimeoutError, ValueError) as error:
            logger.warning(
                "bot.onboarding.topic_register_failed",
                topic=spec.name,
                error=type(error).__name__,
            )
            failed.append(spec)
            continue

        created.append(spec)

    return TopicsSetupResult(created=tuple(created), failed=tuple(failed))
```

- [ ] **Step 4: Run the onboarding tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_onboarding.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/services/onboarding.py tests/test_onboarding.py
git commit -m "feat: add onboarding topic orchestrator"
```

---

### Task 4: Implement `/start`, always-on services middleware, and handler tests

**Files:**
- Create: `src/handlers/start.py`
- Modify: `src/handlers/common.py`
- Modify: `src/handlers/__init__.py`
- Modify: `src/middlewares/services.py`
- Modify: `src/core/dispatcher.py`
- Create: `tests/test_start_handler.py`
- Modify: `tests/test_services_middleware.py`
- Modify: `tests/test_dispatcher.py`

**Interfaces:**
- Consumes: `BackendClient.register_telegram_user`, `create_topics`, `TopicSpec`, `Settings`, `ServicesMiddleware`.
- Produces:
  - `cmd_start(message: Message, bot: Bot, settings: Settings, backend_client: BackendClient | None) -> None` in `src/handlers/start.py`.
  - `ServicesMiddleware(backend_client: BackendClient | None, settings: Settings)` injecting both keys.
  - `create_dispatcher` always installs `ServicesMiddleware`.

- [ ] **Step 1: Write the failing middleware and handler tests**

Update `tests/test_services_middleware.py`:

```python
import asyncio
from types import SimpleNamespace

from src.middlewares.services import ServicesMiddleware


def test_services_middleware_injects_client_and_settings() -> None:
    client = object()
    settings = SimpleNamespace(web_app_url="https://example.com")
    middleware = ServicesMiddleware(client, settings)  # type: ignore[arg-type]

    async def handler(event: object, data: dict[str, object]) -> object:
        return data["backend_client"], data["settings"]

    assert asyncio.run(middleware(handler, object(), {})) == (client, settings)
```

Update `tests/test_dispatcher.py`:

```python
def test_dispatcher_installs_services_middleware_without_backend_config(
    make_settings: Callable[..., Settings],
) -> None:
    dispatcher = create_dispatcher(make_settings())

    assert any(
        isinstance(middleware, ServicesMiddleware)
        for middleware in dispatcher.update.outer_middleware
    )
```

Create `tests/test_start_handler.py` with a fake harness:

```python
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

    async def answer(self, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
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

    async def register_telegram_user(self, telegram_id: int, **kwargs: Any) -> dict[str, Any]:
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


def run_start(message: FakeMessage, bot: FakeBot, backend: FakeBackendClient | None) -> None:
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
    assert "Сейчас создам 4 темы" in message.answers[0][0]
    assert message.answers[1][0].startswith("Готово")
    keyboard = message.answers[1][1]
    assert isinstance(keyboard, InlineKeyboardMarkup)
    button = keyboard.inline_keyboard[0][0]
    assert isinstance(button.web_app, WebAppInfo)
    assert button.web_app.url == "https://milly.example"
    assert bot.created == ["Задачи", "Напоминания", "Финансы", "Поддержка"]
    assert [call["name"] for call in backend.topic_calls] == [
        "tasks",
        "reminder",
        "finance",
        "support",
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
```

- [ ] **Step 2: Run the handler and middleware tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_start_handler.py tests/test_services_middleware.py tests/test_dispatcher.py -q`

Expected: FAIL with missing `src.handlers.start` and the old middleware signature.

- [ ] **Step 3: Update `ServicesMiddleware` and the dispatcher**

Replace `src/middlewares/services.py` with:

```python
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from src.core.config import Settings
from src.services.backend_client import BackendClient


class ServicesMiddleware(BaseMiddleware):
    """Middleware that injects shared application services into handler data."""

    def __init__(
        self,
        backend_client: BackendClient | None,
        settings: Settings,
    ) -> None:
        """
        Initialize the services middleware.

        Purpose:
            Store the optional backend client and application settings that
            handlers receive through update data.

        Args:
            backend_client: Signed backend client, or ``None`` when the backend
                is not configured.
            settings: Application settings used by handlers.
        """
        self._backend_client = backend_client
        self._settings = settings

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """
        Inject the backend client and settings and invoke the next handler.

        Purpose:
            Make ``data["backend_client"]`` and ``data["settings"]`` available
            to every handler without importing application wiring.

        Args:
            handler: Next middleware or handler in the chain.
            event: Incoming Telegram object.
            data: Middleware data passed to the handler.

        Returns:
            Any: The result returned by the wrapped handler.
        """
        data["backend_client"] = self._backend_client
        data["settings"] = self._settings
        return await handler(event, data)
```

In `src/core/dispatcher.py`, always install the middleware:

```python
    backend_client: BackendClient | None = None
    if settings.backend_api_base_url and settings.backend_hmac_secret is not None:
        backend_client = BackendClient(
            settings.backend_api_base_url,
            settings.backend_hmac_secret.get_secret_value(),
            timeout_seconds=settings.backend_request_timeout_seconds,
        )

    dispatcher.update.outer_middleware(
        ServicesMiddleware(backend_client, settings)
    )
```

Update the `create_dispatcher` docstring notes accordingly.

- [ ] **Step 4: Implement the handler and remove the old `/start`**

Create `src/handlers/start.py`:

```python
"""The `/start` onboarding handler."""

from __future__ import annotations

from html import escape as html_escape

import aiohttp
import structlog
from aiogram import Bot, Router
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from src.core.config import Settings
from src.services.backend_client import BackendApiError, BackendClient
from src.services.onboarding import create_topics

logger = structlog.get_logger(__name__)

router = Router(name="start")

_REGISTRATION_FAILED = "Не удалось завершить регистрацию. Попробуй ещё раз позже."
_REGISTRATION_UNAVAILABLE = "Сервис регистрации временно недоступен. Попробуй позже."
_TOPICS_WARNING = (
    "Сейчас создам 4 темы — «Задачи», «Напоминания», «Финансы» и «Поддержка», "
    "чтобы нам было удобно общаться."
)
_TOPICS_FAILED = (
    "Некоторые темы не удалось создать. Я всё равно покажу, что умею — "
    "попробуй открыть Mini App."
)
_READY = (
    "Готово 🥳. Теперь давай я покажу, что умею — открывай Mini App кнопкой ниже ⬇️"
)


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    bot: Bot,
    settings: Settings,
    backend_client: BackendClient | None,
) -> None:
    """
    Register or greet the user and run first-time onboarding.

    Purpose:
        Call the bot-only backend registration route, greet existing users,
        and for new users create four topics, register them, and offer the
        Mini App.

    Args:
        message: Incoming ``/start`` message.
        bot: Bot used to create forum topics.
        settings: Application settings containing ``web_app_url``.
        backend_client: Signed backend client, or ``None`` when the backend is
            not configured.

    Notes:
        - Existing users receive only the greeting.
        - The warning is sent before the first ``createForumTopic`` call.
        - The final message always carries the Mini App button for new users.
        - User text is HTML-escaped for the default parse mode.
        - No tokens, signatures, or request bodies are logged.
    """
    user = message.from_user
    if user is None:
        logger.warning("bot.start.missing_user")
        return

    if backend_client is None:
        await message.answer(_REGISTRATION_UNAVAILABLE)
        return

    try:
        registration = await backend_client.register_telegram_user(
            user.id,
            first_name=user.first_name,
            last_name=user.last_name,
            username=user.username,
            language_code=user.language_code,
            is_premium=bool(user.is_premium),
            is_bot=user.is_bot,
            added_to_attachment_menu=user.added_to_attachment_menu,
        )
    except (BackendApiError, aiohttp.ClientError, TimeoutError, ValueError) as error:
        logger.warning(
            "bot.start.registration_failed",
            telegram_id=user.id,
            error=type(error).__name__,
        )
        await message.answer(_REGISTRATION_FAILED)
        return

    if not bool(registration.get("is_new")):
        await message.answer(f"Привет {html_escape(user.first_name)}, я тут!")
        return

    await message.answer(_TOPICS_WARNING)
    result = await create_topics(
        bot,
        backend_client,
        telegram_id=user.id,
        chat_id=message.chat.id,
    )
    if result.failed:
        await message.answer(_TOPICS_FAILED)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Открыть Mini App",
                    web_app=WebAppInfo(url=settings.web_app_url),
                )
            ]
        ]
    )
    await message.answer(_READY, reply_markup=keyboard)
```

In `src/handlers/common.py`, remove the `/start` handler and all imports
that only it used; keep the `/help` handler and its `Router`, `Command`,
and `Message` imports.

In `src/handlers/__init__.py`:

```python
from aiogram import Router

from src.handlers.common import router as common_router
from src.handlers.errors import router as errors_router
from src.handlers.start import router as start_router

router = Router(name="root")
router.include_router(start_router)
router.include_router(common_router)
router.include_router(errors_router)
```

- [ ] **Step 5: Run the handler, middleware, and dispatcher tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_start_handler.py tests/test_services_middleware.py tests/test_dispatcher.py -q`

Expected: PASS.

- [ ] **Step 6: Run the full bot suite**

Run: `.venv/bin/python -m pytest -q`

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/handlers/start.py src/handlers/common.py src/handlers/__init__.py \
  src/middlewares/services.py src/core/dispatcher.py \
  tests/test_start_handler.py tests/test_services_middleware.py \
  tests/test_dispatcher.py
git commit -m "feat: implement /start onboarding"
```

---

### Task 5: Update documentation and run final checks

**Files:**
- Modify: `AGENTS.md`
- No code changes.

- [ ] **Step 1: Update `AGENTS.md`**

- Add `src/handlers/start.py` and `src/services/onboarding.py` to the
  structure section.
- Document `/start`: backend registration, existing-user greeting, four
  topics, Mini App button.
- Add `WEB_APP_URL` to the config table.
- Document the Threaded Mode prerequisite for private-chat topics.
- Note that `ServicesMiddleware` is always installed and may inject
  `backend_client=None`.
- Note that backend `BACKEND_API_BASE_URL`/`BACKEND_HMAC_SECRET` are
  required for registration but optional at startup.

- [ ] **Step 2: Run the full test suite and pre-commit**

```bash
.venv/bin/python -m pytest
pre-commit run --all-files
```

Expected: all tests pass; pre-commit passes. While the repository has
untracked files, use:

```bash
pre-commit run --files $(git ls-files --others --exclude-standard)
```

for the new spec/plan and handler files.

- [ ] **Step 3: Verify no unrelated behavior changed**

Check that:

- `/help` still replies with its existing text;
- the dispatcher still uses `RedisStorage`;
- `create_bot` still sets HTML parse mode;
- no new dependencies were added to `pyproject.toml`.

- [ ] **Step 4: Commit**

```bash
git add AGENTS.md docs/superpowers/specs/2026-11-16-bot-start-onboarding-design.md \
  docs/superpowers/plans/2026-11-16-bot-start-onboarding.md
git commit -m "docs: document /start onboarding"
```
