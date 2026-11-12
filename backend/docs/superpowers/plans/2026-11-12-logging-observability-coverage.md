# Logging and Observability Coverage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the missing structured log events, request context, safe Telegram failure diagnostics, auth audit events, startup/shutdown events, and redaction without changing HTTP contracts, database state, retry behavior, or existing event names.

**Architecture:** Every change is log-only. The structlog pipeline gains service/environment/pid/logger fields and a redaction processor; the request context carries client IP and host; entrypoints label API, worker, and scheduler; auth validators emit closed-set failure reasons; reminder delivery emits per-failure events plus a per-run summary; unexpected background failures keep their traceback. Existing events and return types stay intact.

**Tech Stack:** Python 3.14, structlog 26.1, FastAPI, Starlette, SQLAlchemy 2 async, Taskiq, pytest, mypy, ruff.

**Spec:** `docs/superpowers/specs/2026-11-12-logging-observability-coverage-design.md`

## Global Constraints

- Log-only changes: no API paths, status codes, JSON bodies, DB schema, migrations, retry policy, transaction boundaries, or return types change.
- Existing event names and fields stay: `http.request.completed`, `api.error`, `api.error_details_dropped`, `task.finished`, `task.reminders_dispatched`, `task.series_generated`, `task.reminder_dispatch_failed`, `task.series_generation_failed`, `auth.refresh_completed`, `auth.refresh_rejected`, `auth.logout_completed`, `admin.disabled`, `admin.mounted`, `db.readiness_failed`.
- New events are additive: `app.startup`, `app.shutdown`, `worker.startup`, `worker.shutdown`, `auth.login.succeeded`, `auth.login.failed`, `admin.login.succeeded`, `admin.login.failed`, `admin.logout`, `task.reminder_delivery_failed`, `task.reminder_dispatch_summary`.
- Never log request bodies, tokens, `initData`, cookies, passwords, SQL parameters, reminder text, widget HTML, or chat data. Redaction is defense in depth for explicit kwargs, not a substitute for safe fields.
- Telegram sender failures never log a traceback, exception message, URL, response description, token, text, or HTML. Only `http_status` and integer `telegram_error_code` are safe.
- `TelegramBotSender` keeps raising `RuntimeError` with `_SAFE_ERROR`, `raise ... from None`, and `__suppress_context__ is True`; `last_error` stored in the DB stays `"RuntimeError"`.
- `ReminderDispatcher.dispatch_due() -> int` and `task.reminders_dispatched count=sent` stay unchanged.
- `configure_logging(settings)` remains valid; the new `service` argument is keyword-only with default `"api"`.
- No new runtime or dev dependencies.
- Every new or changed function, method, and class needs an English docstring in the project template; stale docstrings are updated in the same change.
- Commit each task locally as its own commit; do not push, merge, or amend. The human partner approved local task commits for this run.

## Review Focus

- A Telegram outage must never leak the bot token, reminder text, or widget HTML into logs, including through tracebacks or exception messages.
- A request whose ASGI scope has no `client` or `Host` must keep working and must not emit `null` context fields.
- Foreign stdlib records from Taskiq/Uvicorn must remain valid JSON and carry `service`, `environment`, `pid`, and `logger`.
- Invalid init data must log only a closed reason code, never raw `initData` or the Telegram user payload.
- A reminder run stopped by the deadline or by the batch limit must still emit a summary and leave all pending reminders for the next run.

---

### Task 1: Enrich the logging pipeline with runtime context and redaction

**Files:**
- Modify: `src/backend/core/logging.py:1-79`
- Modify: `src/backend/main.py:137`
- Modify: `src/backend/tasks/worker.py:12-13`
- Test: `tests/test_logging.py` (create)
- Test: `tests/logging_helpers.py` (create)

**Interfaces:**
- Consumes: `Settings.app_env`, `Settings.log_level`, `Settings.log_json`.
- Produces:
  - `configure_logging(settings: Settings, *, service: str = "api") -> None`
  - `SENSITIVE_LOG_KEYS: frozenset[str]`
  - `redact_sensitive_values(logger: object, method_name: str, event_dict: structlog.types.EventDict) -> structlog.types.EventDict`
  - `_runtime_context(service: str, environment: str) -> structlog.types.Processor`

- [ ] **Step 1: Write the failing context and redaction tests**

Create `tests/logging_helpers.py` so later tasks can swap module loggers for a
deterministic double:

```python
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
```

Create `tests/test_logging.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_logging.py -q`

Expected: FAIL because `configure_logging` does not accept `service` and adds no runtime or redaction processors.

- [ ] **Step 3: Implement the processors and signature**

In `src/backend/core/logging.py`, import `os`, define `SENSITIVE_LOG_KEYS`, add `_runtime_context`, and add `redact_sensitive_values`:

```python
SENSITIVE_LOG_KEYS = frozenset(
    {
        "access_token",
        "authorization",
        "bot_token",
        "chat_data",
        "cookie",
        "html",
        "init_data",
        "initdata",
        "password",
        "refresh_token",
        "secret",
        "set-cookie",
        "text",
        "token",
    }
)


def _runtime_context(service: str, environment: str) -> structlog.types.Processor:
    """Return a processor that adds service, environment, and pid."""

    def processor(
        logger: object,
        method_name: str,
        event_dict: structlog.types.EventDict,
    ) -> structlog.types.EventDict:
        event_dict.setdefault("service", service)
        event_dict.setdefault("environment", environment)
        event_dict.setdefault("pid", os.getpid())
        return event_dict

    return processor


def redact_sensitive_values(
    logger: object,
    method_name: str,
    event_dict: structlog.types.EventDict,
) -> structlog.types.EventDict:
    """Replace top-level sensitive log values with a redaction marker."""
    for key in list(event_dict):
        if key.lower() in SENSITIVE_LOG_KEYS:
            event_dict[key] = "[REDACTED]"
    return event_dict
```

Set the signature to `def configure_logging(settings: Settings, *, service: str = "api") -> None`. Build `shared_processors` in this order:

```python
shared_processors: list[structlog.types.Processor] = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_log_level,
    structlog.stdlib.add_logger_name,
    _runtime_context(service, settings.app_env),
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    structlog.processors.StackInfoRenderer(),
    structlog.processors.format_exc_info,
    redact_sensitive_values,
]
```

Update the docstring to document `service` and the added fields. Keep the rest of the pipeline unchanged.

Change callers:

- `src/backend/main.py:137` -> `configure_logging(settings, service="api")`
- `src/backend/tasks/worker.py:13` -> `configure_logging(settings, service="worker")`

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_logging.py tests/test_error_middleware.py -q`

Expected: PASS.

---

### Task 2: Bind client IP and Host to request-scoped logs

**Files:**
- Modify: `src/backend/core/middleware.py:93-103`
- Test: `tests/test_error_middleware.py:138-159` (extend existing access-log test area)
- Test: `tests/test_middleware.py` (create missing-scope test)

**Interfaces:**
- Consumes: request `scope["client"]` and the `Host` header.
- Produces: context keys `client_ip` and `host` only when present.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_error_middleware.py`:

```python
async def test_access_log_includes_client_ip_and_host(
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Include the client address and Host header in the access log."""
    configure_logging(settings)
    root_logger = logging.getLogger()
    root_logger.addHandler(caplog.handler)
    transport = ASGITransport(app=_middleware_app(settings))
    try:
        with caplog.at_level(logging.INFO):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                await client.get("/")
    finally:
        root_logger.removeHandler(caplog.handler)

    event = next(
        record.msg
        for record in caplog.records
        if isinstance(record.msg, dict)
        and record.msg.get("event") == "http.request.completed"
    )
    assert event["client_ip"] == "127.0.0.1"
    assert event["host"] == "test"
```

Add to `tests/test_middleware.py`:

```python
async def test_request_context_tolerates_missing_client_and_host(
    settings: Settings,
) -> None:
    """Omit client_ip and host instead of failing on a minimal ASGI scope."""
    captured: list[dict[str, object]] = []

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        """Capture the bound context variables."""
        captured.append(dict(structlog.contextvars.get_contextvars()))

    async def receive() -> Message:
        """Return a disconnect message."""
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        """Discard outgoing messages."""

    middleware = RequestContextMiddleware(inner)
    scope: Scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [],
    }
    await middleware(scope, receive, send)

    assert "client_ip" not in captured[0]
    assert "host" not in captured[0]
```

Add `import structlog` and `RequestContextMiddleware` to the test imports.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_error_middleware.py::test_access_log_includes_client_ip_and_host tests/test_middleware.py::test_request_context_tolerates_missing_client_and_host -q`

Expected: FAIL because `client_ip` and `host` are not bound.

- [ ] **Step 3: Bind the request source fields**

In `RequestContextMiddleware.__call__`, replace the single `bind_contextvars` call with conditional binding:

```python
context: dict[str, object] = {
    "request_id": request_id,
    "method": method,
    "path": path,
}
client = scope.get("client")
if client is not None:
    context["client_ip"] = client[0]
host = Headers(scope=scope).get("host")
if host is not None:
    context["host"] = host
structlog.contextvars.bind_contextvars(**context)
```

Update the middleware docstring's Notes to mention `client_ip` and `host`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_error_middleware.py tests/test_middleware.py -q`

Expected: PASS.

---

### Task 3: Log API and worker startup/shutdown and label the scheduler process

**Files:**
- Modify: `src/backend/main.py:56-96`
- Modify: `src/backend/tasks/worker.py:16-55`
- Create: `src/backend/tasks/scheduler.py`
- Modify: `compose.yml:232-239`
- Test: `tests/test_lifespan_logging.py` (create)
- Test: `tests/test_task_worker.py` (create)

**Interfaces:**
- Consumes: `Settings.app_env`, `Settings.debug`, `Settings.docs_enabled`, `Settings.rate_limit_enabled`.
- Produces:
  - `app.startup` fields: `environment`, `debug`, `docs_enabled`, `rate_limit_enabled`
  - `app.shutdown`
  - `worker.startup` field: `environment`
  - `worker.shutdown`
  - `backend.tasks.scheduler.scheduler: TaskiqScheduler`

- [ ] **Step 1: Write the failing startup/shutdown tests**

Create `tests/test_lifespan_logging.py`:

```python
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
    monkeypatch.setattr("backend.main.importlib.import_module", lambda name: fake_module)
    monkeypatch.setattr("backend.main.logger", recorder)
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
```

Create `tests/test_task_worker.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_lifespan_logging.py tests/test_task_worker.py -q`

Expected: FAIL because `app.startup`, `app.shutdown`, `worker.startup`, `worker.shutdown`, and `backend.tasks.scheduler` do not exist.

- [ ] **Step 3: Implement the lifecycle logs and scheduler entrypoint**

In `src/backend/main.py`:

- Add `import structlog` and `logger = structlog.get_logger(__name__)`.
- In `lifespan`, read `settings = app.state.settings`.
- After `await broker.startup()`, emit:

```python
logger.info(
    "app.startup",
    environment=settings.app_env,
    debug=settings.debug,
    docs_enabled=settings.docs_enabled,
    rate_limit_enabled=settings.rate_limit_enabled,
)
```

- In the `finally` block, emit `logger.info("app.shutdown")` before releasing the broker and database.
- Update the lifespan docstring.

In `src/backend/tasks/worker.py`, add a module logger and emit `logger.info("worker.startup", environment=settings.app_env)` at the start of `startup`, and `logger.info("worker.shutdown")` at the start of `shutdown`. Update both docstrings.

Create `src/backend/tasks/scheduler.py`:

```python
from __future__ import annotations

from backend.core.config import get_settings
from backend.core.logging import configure_logging
from backend.tasks.broker import scheduler
from backend.tasks.delivery import dispatch_task_reminders  # noqa: F401
from backend.tasks.generation import generate_task_series  # noqa: F401

settings = get_settings()
configure_logging(settings, service="scheduler")

__all__ = ["scheduler"]
```

Add a module docstring stating that it configures the scheduler process and exposes the scheduler for the Taskiq CLI.

Change `compose.yml:235` from `backend.tasks.worker:scheduler` to `backend.tasks.scheduler:scheduler`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_lifespan_logging.py tests/test_task_worker.py tests/test_tasks.py tests/test_reminder_delivery.py -q`

Expected: PASS.

---

### Task 4: Log auth login success and closed-set init-data failure reasons

**Files:**
- Modify: `src/backend/infrastructure/auth/init_data.py:1-165`
- Modify: `src/backend/application/auth/service.py:130-177`
- Test: `tests/test_init_data.py`
- Test: `tests/test_auth_service.py:477-490`

**Interfaces:**
- Consumes: `LoginResult.is_new`, `TelegramUser.id`.
- Produces:
  - `auth.login.succeeded` fields: `user_id`, `telegram_id`, `is_new_user`
  - `auth.login.failed` field: `reason` from the closed set in the spec
  - `_invalid(reason: str) -> NoReturn`

- [ ] **Step 1: Write the failing auth-log tests**

Add to `tests/test_init_data.py`:

```python
import pytest

from backend.core.errors import UnauthorizedError
from backend.infrastructure.auth import init_data
from tests.logging_helpers import LogRecorder


def _init_data_with_auth_date(value: str) -> str:
    """Build signed init data with a deliberately malformed auth_date."""
    fields = {"auth_date": value, "user": json.dumps({"id": 123, "first_name": "Ivan"})}
    return urlencode({**fields, "hash": _hash(fields)})


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ("", "empty"),
        (make_init_data() + f"&auth_date={int(NOW.timestamp())}", "duplicate_keys"),
        (make_init_data().split("&hash=")[0], "missing_fields"),
        (make_init_data().rsplit("hash=", 1)[0] + "hash=not-hex", "malformed_hash"),
        (make_init_data().replace("Ivan", "Mallory"), "signature_mismatch"),
        (_init_data_with_auth_date("not-an-int"), "malformed_auth_date"),
        (make_init_data(auth_date=int(NOW.timestamp()) - 3601), "expired"),
        (make_init_data(auth_date=int(NOW.timestamp()) + 61), "future_dated"),
        (make_init_data(user={"id": "123", "first_name": "Ivan"}), "malformed_user"),
        (make_init_data(user={"id": 123, "first_name": "Bot", "is_bot": True}), "bot_user"),
    ],
)
def test_rejected_init_data_logs_closed_reason(
    raw: str,
    reason: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log only the rejection reason and never the raw init data."""
    recorder = LogRecorder()
    monkeypatch.setattr(init_data, "logger", recorder)

    with pytest.raises(UnauthorizedError):
        validate_init_data(raw, bot_token=BOT_TOKEN, max_age_seconds=3600, now=NOW)

    assert recorder.calls == [("warning", "auth.login.failed", {"reason": reason})]
    assert raw not in repr(recorder.calls)


def test_unparseable_query_logs_malformed_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log malformed_query when the query parser itself rejects the input."""
    recorder = LogRecorder()

    def fail_parse(*args: object, **kwargs: object) -> None:
        """Raise the parser error exercised by the validator."""
        raise ValueError("bad query")

    monkeypatch.setattr(init_data, "logger", recorder)
    monkeypatch.setattr(init_data, "parse_qsl", fail_parse)

    with pytest.raises(UnauthorizedError):
        validate_init_data("raw", bot_token=BOT_TOKEN, max_age_seconds=3600, now=NOW)

    assert recorder.calls == [("warning", "auth.login.failed", {"reason": "malformed_query"})]
```

Add to `tests/test_auth_service.py`:

```python
from tests.logging_helpers import LogRecorder


async def test_login_logs_success_without_raw_init_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log the authenticated identity without the raw init data."""
    recorder = LogRecorder()
    repository = FakeAuthRepository()
    service = make_service(repository)
    monkeypatch.setattr("backend.application.auth.service.logger", recorder)

    result = await service.login("raw-init-data")

    level, event, fields = recorder.calls[-1]
    assert (level, event) == ("info", "auth.login.succeeded")
    assert fields["user_id"] == result.user.id
    assert fields["telegram_id"] == 123
    assert fields["is_new_user"] is True
    assert "raw-init-data" not in repr(recorder.calls)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_init_data.py tests/test_auth_service.py -q`

Expected: FAIL because no login events are emitted.

- [ ] **Step 3: Implement the login events**

In `src/backend/infrastructure/auth/init_data.py`:

- Add `import structlog` and `logger = structlog.get_logger(__name__)`.
- Change `_invalid` to accept `reason: str`, log `logger.warning("auth.login.failed", reason=reason)`, then raise `UnauthorizedError(_INVALID_INIT_DATA)`.
- Update every call site with the exact reason values from the spec and the test table. Log `reason="malformed_user"` before raising in the two `except` blocks for JSON decoding and Pydantic validation.
- Update the docstrings of `_invalid` and `validate_init_data` to state that only the closed reason code is logged.

In `src/backend/application/auth/service.py`, at the end of `login` before constructing `LoginResult`, emit:

```python
logger.info(
    "auth.login.succeeded",
    user_id=identity.user.id,
    telegram_id=data.id,
    is_new_user=is_new,
)
```

Update the `login` docstring Notes: it now logs the identity fields but never raw init data.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_init_data.py tests/test_auth_service.py tests/test_auth_api.py -q`

Expected: PASS.

---

### Task 5: Log admin login and logout without credentials

**Files:**
- Modify: `src/backend/admin/auth.py:1-130`
- Test: `tests/test_admin_auth.py:58-118`

**Interfaces:**
- Produces:
  - `admin.login.succeeded` (info)
  - `admin.login.failed` (warning) with `reason="invalid_credentials"`
  - `admin.logout` (info)

- [ ] **Step 1: Write the failing admin-log tests**

Add to `tests/test_admin_auth.py`:

```python
from tests.logging_helpers import LogRecorder


async def test_login_logs_success_and_failure_without_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Audit admin login outcomes without logging the username or password."""
    recorder = LogRecorder()
    monkeypatch.setattr("backend.admin.auth.logger", recorder)
    auth = _auth()

    assert await auth.login(
        _request(form={"username": "admin", "password": "wrong"})
    ) is False
    assert await auth.login(
        _request(form={"username": "admin", "password": "correct-horse-battery"})
    ) is True

    assert ("warning", "admin.login.failed", {"reason": "invalid_credentials"}) in recorder.calls
    assert ("info", "admin.login.succeeded", {}) in recorder.calls
    rendered = repr(recorder.calls)
    assert "correct-horse-battery" not in rendered
    assert "wrong" not in rendered


async def test_logout_logs_event(monkeypatch: pytest.MonkeyPatch) -> None:
    """Audit admin logout."""
    recorder = LogRecorder()
    monkeypatch.setattr("backend.admin.auth.logger", recorder)
    auth = _auth()
    request = _request(form={"username": "admin", "password": "correct-horse-battery"})
    assert await auth.login(request) is True

    assert await auth.logout(request) is True

    assert ("info", "admin.logout", {}) in recorder.calls
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_admin_auth.py -q`

Expected: FAIL because no admin audit events are emitted.

- [ ] **Step 3: Implement the admin audit events**

In `src/backend/admin/auth.py`, add `import structlog` and
`logger = structlog.get_logger(__name__)`.

- In `login`, after the credential comparisons, if they do not match log
  `logger.warning("admin.login.failed", reason="invalid_credentials")` and
  return `False`; otherwise log `logger.info("admin.login.succeeded")` before
  storing the fingerprint.
- In `logout`, log `logger.info("admin.logout")` before clearing the session.
- Update the method docstrings to mention the audit events and that no
  credentials are logged.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_admin_auth.py tests/test_admin.py -q`

Expected: PASS.

---

### Task 6: Expose safe diagnostics from Telegram sender failures

**Files:**
- Modify: `src/backend/infrastructure/telegram/sender.py:1-250`
- Test: `tests/test_reminder_delivery.py:176-210`

**Interfaces:**
- Consumes: `urllib.error.HTTPError`, `http.client.HTTPException`.
- Produces:
  - `_safe_runtime_error(*, http_status: int | None = None, telegram_error_code: int | None = None) -> RuntimeError`
  - Attributes on the raised `RuntimeError`: `http_status`, `telegram_error_code`
  - `_telegram_error_code(error: HTTPError) -> int | None` reading at most 4096 bytes

- [ ] **Step 1: Write the failing sender tests**

Add to `tests/test_reminder_delivery.py`:

```python
from io import BytesIO
from urllib.error import HTTPError


async def test_telegram_sender_http_error_exposes_safe_status_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expose only safe Telegram diagnostics on an HTTP rejection."""
    settings = Settings(_env_file=None, telegram_bot_token="123:secret")
    sender = TelegramBotSender(settings)

    def failing_urlopen(request: Request, timeout: float | None = None) -> FakeResponse:
        """Raise an HTTP error carrying a Telegram error_code."""
        raise HTTPError(
            "https://api.telegram.org/bot123:secret/sendWidget",
            403,
            "Forbidden",
            None,
            BytesIO(
                b'{"ok": false, "error_code": 403, '
                b'"description": "Forbidden: bot was blocked by the user"}'
            ),
        )

    monkeypatch.setattr(telegram_sender, "urlopen", failing_urlopen)

    with pytest.raises(RuntimeError) as excinfo:
        await sender.send_widget(7, html="<html>Card</html>", chat_data="Secret reminder text")

    error = excinfo.value
    assert getattr(error, "http_status") == 403
    assert getattr(error, "telegram_error_code") == 403
    assert "123:secret" not in repr(error)
    assert "Secret reminder text" not in repr(error)
    assert isinstance(error.__cause__, type(None))
    assert error.__suppress_context__ is True
```

Extend the existing network-failure test with:

```python
    assert getattr(excinfo.value, "http_status") is None
    assert getattr(excinfo.value, "telegram_error_code") is None
```

Extend the existing rejected-payload test with the same two assertions.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_reminder_delivery.py -q`

Expected: FAIL because the raised `RuntimeError` has no `http_status` or `telegram_error_code`.

- [ ] **Step 3: Implement the safe diagnostics**

In `src/backend/infrastructure/telegram/sender.py`:

- Add `from urllib.error import HTTPError` next to the existing `urllib` imports.
- Add `_safe_runtime_error` and `_telegram_error_code`:

```python
def _safe_runtime_error(
    *,
    http_status: int | None = None,
    telegram_error_code: int | None = None,
) -> RuntimeError:
    """Build the generic sender error with safe diagnostic attributes."""
    error = RuntimeError(_SAFE_ERROR)
    setattr(error, "http_status", http_status)
    setattr(error, "telegram_error_code", telegram_error_code)
    return error


def _telegram_error_code(error: HTTPError) -> int | None:
    """Extract only the integer error_code from a bounded error body."""
    try:
        document = json.loads(error.read(4096).decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(document, dict):
        return None
    code = document.get("error_code")
    return code if type(code) is int else None
```

- In `_post`, catch `HTTPError` before `OSError`, and raise
  `_safe_runtime_error(http_status=error.code, telegram_error_code=_telegram_error_code(error)) from None`.
- Keep the existing `except (OSError, HTTPException, ValueError)` branch raising
  `_safe_runtime_error() from None`.
- In `_message_id`, replace `raise RuntimeError(_SAFE_ERROR)` with
  `raise _safe_runtime_error()`.
- Update docstrings for `_post`, `_message_id`, `send_widget`, and `send_text`:
  only `http_status` and `telegram_error_code` are exposed; description, token,
  text, and HTML are never logged or included.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_reminder_delivery.py -q`

Expected: PASS.

---

### Task 7: Log reminder delivery failures and a per-run summary

**Files:**
- Modify: `src/backend/application/task_management/reminders.py:99-283,439-483`
- Test: `tests/test_task_management_reminders.py:1090-1210` (failure tests)
- Test: `tests/test_task_management_reminders.py:915-1010` (batch/deadline tests)

**Interfaces:**
- Consumes: safe attributes from Task 6 via `getattr(error, "http_status", None)` and `getattr(error, "telegram_error_code", None)`.
- Produces:
  - `_record_failure(...) -> bool` (returns `True` when the attempt was final)
  - `_log_delivery_failure(reminder, *, scheduled_for, attempts, final, error=None, reason=None, next_attempt_at=None) -> None`
  - `task.reminder_delivery_failed` fields: `reminder_id`, `user_id`, `task_id`, `series_id`, `scheduled_for`, `attempts`, `final`, `error_type`, `http_status`, `telegram_error_code`, optional `reason`, optional `next_attempt_at`
  - `task.reminder_dispatch_summary` fields: `sent`, `failed_final`, `retry_scheduled`, `cancelled`, `skipped`, `errors`, `due_count`, `processed`, `timed_out`, `batch_full`, `duration_ms`

- [ ] **Step 1: Write the failing reminder-log tests**

Add `from tests.logging_helpers import LogRecorder` to
`tests/test_task_management_reminders.py`.

In `test_sender_failure_marks_pending_with_backoff_and_clears_lock`, add a
`monkeypatch: pytest.MonkeyPatch` parameter, install a recorder, replace the
existing `sent = await dispatcher.dispatch_due()` line with the recorded call,
then append the failure assertions after the existing delivery assertions:

```python
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)

    sent = await dispatcher.dispatch_due()

    _, event, failure = next(
        call for call in recorder.calls if call[1] == "task.reminder_delivery_failed"
    )
    assert event == "task.reminder_delivery_failed"
    assert failure["reminder_id"] == reminder.id
    assert failure["attempts"] == 1
    assert failure["final"] is False
    assert failure["error_type"] == "RuntimeError"
    assert "telegram is down" not in repr(recorder.calls)
```

In `test_final_failure_marks_failed_and_clears_before_due_slot`, do the same and
append:

```python
    level, _, failure = next(
        call for call in recorder.calls if call[1] == "task.reminder_delivery_failed"
    )
    assert level == "error"
    assert failure["final"] is True
    assert failure["attempts"] == 5
```

In `test_missing_telegram_profile_fails_delivery_without_sending`, do the same
and append:

```python
    _, _, failure = next(
        call for call in recorder.calls if call[1] == "task.reminder_delivery_failed"
    )
    assert failure["reason"] == "telegram_profile_missing"
    assert failure["final"] is True
```

Add a summary test:

```python
async def test_dispatch_logs_summary_with_failure_counters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Summarize sent, retry, and due counts at the end of a run."""
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)
    repository = FakeTaskManagementRepository()
    _, reminder = make_scheduled_reminder(repository)
    sender = FakeSender(error=RuntimeError("telegram is down"))
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    _, _, summary = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_summary"
    )
    assert sent == 0
    assert summary["sent"] == 0
    assert summary["retry_scheduled"] == 1
    assert summary["due_count"] == 1
    assert summary["processed"] == 1
    assert summary["timed_out"] is False
    assert summary["batch_full"] is False
    assert summary["errors"] == 0
```

Add a batch-full test:

```python
async def test_dispatch_summary_marks_full_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mark the summary when the candidate count reaches the batch size."""
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)
    monkeypatch.setattr("backend.application.task_management.reminders._DISPATCH_BATCH_SIZE", 1)
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    dispatcher = make_dispatcher(repository, FakeSender())

    await dispatcher.dispatch_due()

    level, _, summary = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_summary"
    )
    assert level == "warning"
    assert summary["batch_full"] is True
```

Add an unexpected-error test:

```python
async def test_unexpected_dispatch_error_logs_traceback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log a traceback when one reminder cannot be processed."""
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)

    def fail_claim() -> None:
        """Raise a repository failure for the claimed reminder."""
        raise RuntimeError("database is down")

    repository.on_claim = fail_claim
    dispatcher = make_dispatcher(repository, FakeSender())

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    _, _, failure = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_failed"
    )
    assert failure["reminder_id"] is not None
    assert failure["error_type"] == "RuntimeError"
    assert failure["exc_info"] is True
    _, _, summary = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_summary"
    )
    assert summary["errors"] == 1
```

In `test_dispatch_due_stops_at_deadline`, add `monkeypatch`, install a recorder,
and assert:

```python
    _, _, summary = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_summary"
    )
    assert summary["timed_out"] is True
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`

Expected: FAIL because `task.reminder_delivery_failed` and `task.reminder_dispatch_summary` are not emitted.

- [ ] **Step 3: Implement the failure events and summary**

In `ReminderDispatcher`:

- Track counters in `dispatch_due`: `sent`, `failed_final`, `retry_scheduled`, `cancelled`, `skipped`, `errors`, `processed`, `timed_out`.
- Increment `processed` for every loop iteration after the deadline check.
- Set `timed_out = True` and break when the deadline is reached.
- Increment `skipped` for: missing claim, `next_run_at is None`, already sent, active sending lease, pending backoff, already-failed final, and any branch that only commits without a send/cancel.
- Increment `cancelled` when `_dispatchable_content` returns `None`.
- In the missing-Telegram branch, call `_log_delivery_failure(..., final=True, reason="telegram_profile_missing")` and increment `failed_final`.
- In the sender `except` branch, call `final = await self._record_failure(...)`; increment `failed_final` if `final` else `retry_scheduled`.
- In the outer `except Exception`, increment `errors` and pass `exc_info=True` to `task.reminder_dispatch_failed`. Keep the existing `error` field and add `error_type` with the same exception type name, so existing dashboards and the spec both keep working.

Add `_log_delivery_failure`:

```python
    def _log_delivery_failure(
        self,
        reminder: TaskReminder,
        *,
        scheduled_for: datetime,
        attempts: int,
        final: bool,
        error: Exception | None = None,
        reason: str | None = None,
        next_attempt_at: datetime | None = None,
    ) -> None:
        """Emit one safe delivery-failure event without message content."""
        fields: dict[str, object] = {
            "reminder_id": reminder.id,
            "user_id": reminder.user_id,
            "task_id": reminder.task_id,
            "series_id": reminder.series_id,
            "scheduled_for": scheduled_for.isoformat(),
            "attempts": attempts,
            "final": final,
        }
        if reason is not None:
            fields["reason"] = reason
        if error is not None:
            fields["error_type"] = type(error).__name__
            fields["http_status"] = getattr(error, "http_status", None)
            fields["telegram_error_code"] = getattr(error, "telegram_error_code", None)
        if next_attempt_at is not None:
            fields["next_attempt_at"] = next_attempt_at.isoformat()
        log = logger.error if final else logger.warning
        log("task.reminder_delivery_failed", **fields)
```

Change `_record_failure` to return `bool` (`True` for the final attempt), compute
`next_attempt_at` before marking, call `_log_delivery_failure` for both retry and
final outcomes, and update its docstring.

After the loop, compute `duration_ms` and `batch_full` and emit the summary:

```python
        duration_ms = round((self._monotonic() - started) * 1000, 2)
        batch_full = len(candidates) >= _DISPATCH_BATCH_SIZE
        summary = {
            "sent": sent,
            "failed_final": failed_final,
            "retry_scheduled": retry_scheduled,
            "cancelled": cancelled,
            "skipped": skipped,
            "errors": errors,
            "due_count": len(candidates),
            "processed": processed,
            "timed_out": timed_out,
            "batch_full": batch_full,
            "duration_ms": duration_ms,
        }
        summary_log = (
            logger.warning
            if failed_final or errors or timed_out or batch_full
            else logger.info
        )
        summary_log("task.reminder_dispatch_summary", **summary)
        return sent
```

Update the `dispatch_due` docstring Notes to list the new events and that
successful sends are not logged individually.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_task_management_reminders.py tests/test_reminder_delivery.py tests/test_tasks.py -q`

Expected: PASS.

---

### Task 8: Keep the traceback for unexpected series-generation failures

**Files:**
- Modify: `src/backend/application/task_management/series_generation.py:105-111`
- Test: `tests/test_task_management_series.py:894-925`

**Interfaces:**
- Consumes: `series_user_id` from the candidate tuple.
- Produces: `task.series_generation_failed` fields: `series_id`, `user_id`, `error_type`, `exc_info`.

- [ ] **Step 1: Write the failing traceback assertion**

Change `test_generation_continues_after_one_series_fails_unexpectedly` to accept
`monkeypatch`, install a recorder on
`backend.application.task_management.series_generation.logger`, and assert the
log:

```python
    recorder = LogRecorder()
    monkeypatch.setattr(
        "backend.application.task_management.series_generation.logger",
        recorder,
    )

    created = await generation_service.generate(fixed_now())

    _, event, failure = next(
        call for call in recorder.calls if call[1] == "task.series_generation_failed"
    )
    assert event == "task.series_generation_failed"
    assert failure["series_id"] == bad.id
    assert failure["user_id"] == bad.user_id
    assert failure["error_type"] == "RuntimeError"
    assert failure["exc_info"] is True
```

Add `from tests.logging_helpers import LogRecorder` to the test module.

- [ ] **Step 2: Run the test to verify it fails**

Run: `poetry run pytest tests/test_task_management_series.py::test_generation_continues_after_one_series_fails_unexpectedly -q`

Expected: FAIL because `user_id` is missing and `exc_info` is not passed.

- [ ] **Step 3: Add the fields and traceback**

In the `except Exception` block of `SeriesGenerationService.generate`, change
the warning to keep the existing `error` field and add `error_type` and the
traceback:

```python
logger.warning(
    "task.series_generation_failed",
    series_id=series_id,
    user_id=series_user_id,
    error=type(error).__name__,
    error_type=type(error).__name__,
    exc_info=True,
)
```

Update the `generate` docstring Notes to state that unexpected per-series
failures are logged with a traceback and the series/user identifiers.

- [ ] **Step 4: Run the test to verify it passes**

Run: `poetry run pytest tests/test_task_management_series.py::test_generation_continues_after_one_series_fails_unexpectedly -q`

Expected: PASS.

---

### Task 9: Full verification

**Files:**
- No production files changed in this task.

- [ ] **Step 1: Run the full test suite**

Run: `poetry run pytest -q`

Expected: PASS.

- [ ] **Step 2: Run lint and formatting**

Run: `poetry run ruff check .`

Expected: PASS.

Run: `poetry run ruff format --check src tests`

Expected: PASS.

- [ ] **Step 3: Run static typing**

Run: `poetry run mypy src tests`

Expected: PASS.

- [ ] **Step 4: Update the knowledge graph**

Run: `graphify update .`

Expected: exit code 0.

- [ ] **Step 5: Confirm only intended changes**

Run: `git status --short`

Expected: only the files listed in Tasks 1-8 plus the spec and plan. Each task
already committed its own changes; do not create a verification commit, push,
or merge.
