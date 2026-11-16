import asyncio
import hashlib
import json
from typing import Any

import aiohttp
import pytest
from structlog.testing import capture_logs
from yarl import URL

from src.services.backend_client import BackendApiError, BackendClient
from src.services.signing import build_canonical_string, build_signature

SECRET = "test-bot-secret-0123456789abcdef0123456789abcdef"
TIMESTAMP = 1794744000
NONCE = "abcdef0123456789abcdef0123456789"


class FakeResponse:
    def __init__(self, status: int, payload: object | None = None) -> None:
        self.status = status
        self.payload = payload
        self.headers: dict[str, str] = {"X-Request-ID": "req-1"}

    async def json(self) -> object:
        return self.payload

    async def text(self) -> str:
        return "" if self.payload is None else json.dumps(self.payload)


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, object, dict[str, object]]] = []
        self.closed = False

    async def request(self, method: str, url: object, **kwargs: object) -> FakeResponse:
        self.calls.append((method, url, kwargs))
        return self.response

    async def close(self) -> None:
        self.closed = True


class RecordingSession:
    def __init__(self, timeout: aiohttp.ClientTimeout) -> None:
        self.timeout = timeout
        self.calls: list[tuple[str, object, dict[str, object]]] = []
        self.closed = False

    async def request(self, method: str, url: object, **kwargs: object) -> FakeResponse:
        self.calls.append((method, url, kwargs))
        return FakeResponse(200, {})

    async def close(self) -> None:
        self.closed = True


def make_client(session: FakeSession, **kwargs: Any) -> BackendClient:
    return BackendClient(
        "http://backend:8000/api/v1",
        SECRET,
        session=session,  # type: ignore[arg-type]
        now=lambda: TIMESTAMP,
        nonce_factory=lambda: NONCE,
        **kwargs,
    )


def test_client_signs_repeated_query_keys_and_verifies() -> None:
    fake_session = FakeSession(FakeResponse(200, {"items": []}))
    client = make_client(fake_session)

    result = asyncio.run(
        client.request(
            "GET",
            "/tasks",
            telegram_id=123456789,
            params={"project_ids": [1, 2], "priorities": ["high", "low"]},
        ),
    )

    assert result == {"items": []}
    method, url, kwargs = fake_session.calls[0]
    headers = kwargs["headers"]
    assert isinstance(url, URL)
    assert isinstance(headers, dict)
    canonical = build_canonical_string(
        method=method,
        raw_path=url.raw_path,
        raw_query=url.raw_query_string,
        telegram_id=123456789,
        timestamp=TIMESTAMP,
        nonce=NONCE,
        body_sha256=hashlib.sha256(b"").hexdigest(),
    )
    assert headers["X-Bot-Signature"] == f"v1={build_signature(SECRET, canonical)}"
    assert "project_ids=1&project_ids=2" in url.raw_query_string
    assert "priorities=high&priorities=low" in url.raw_query_string
    assert kwargs["data"] is None


def test_client_preserves_repeated_query_keys_from_pair_sequence() -> None:
    fake_session = FakeSession(FakeResponse(200, {}))
    client = make_client(fake_session)

    asyncio.run(
        client.request(
            "GET",
            "/tasks",
            telegram_id=123,
            params=[("project_ids", 1), ("project_ids", 2)],
        ),
    )

    _, url, _ = fake_session.calls[0]
    assert isinstance(url, URL)
    assert url.raw_query_string == "project_ids=1&project_ids=2"


def test_client_signs_exact_utf8_json_bytes() -> None:
    fake_session = FakeSession(FakeResponse(201, {"id": 1}))
    client = make_client(fake_session)

    result = asyncio.run(
        client.request(
            "POST",
            "/tasks",
            telegram_id=123,
            json_body={"title": "Позвонить маме"},
        ),
    )

    assert result == {"id": 1}
    _, url, kwargs = fake_session.calls[0]
    body = kwargs["data"]
    headers = kwargs["headers"]
    assert isinstance(url, URL)
    assert isinstance(headers, dict)
    assert body == '{"title":"Позвонить маме"}'.encode("utf-8")
    canonical = build_canonical_string(
        method="POST",
        raw_path=url.raw_path,
        raw_query=url.raw_query_string,
        telegram_id=123,
        timestamp=TIMESTAMP,
        nonce=NONCE,
        body_sha256=hashlib.sha256(body).hexdigest(),
    )
    assert headers["X-Bot-Signature"] == f"v1={build_signature(SECRET, canonical)}"
    assert headers["Content-Type"] == "application/json"


def test_client_returns_none_for_204() -> None:
    fake_session = FakeSession(FakeResponse(204))
    client = make_client(fake_session)

    assert asyncio.run(client.request("DELETE", "/tasks/1", telegram_id=123)) is None


def test_client_returns_none_for_empty_body() -> None:
    fake_session = FakeSession(FakeResponse(200))
    client = make_client(fake_session)

    assert asyncio.run(client.request("GET", "/tasks", telegram_id=123)) is None


def test_client_raises_backend_api_error_from_envelope() -> None:
    payload = {
        "error": True,
        "code": "not_found",
        "message": "Task not found",
        "description": "Задача не найдена",
        "details": None,
        "request_id": "req-9",
    }
    fake_session = FakeSession(FakeResponse(404, payload))
    client = make_client(fake_session)

    with pytest.raises(BackendApiError) as exc_info:
        asyncio.run(client.request("GET", "/tasks/1", telegram_id=123))

    error = exc_info.value
    assert error.status == 404
    assert error.code == "not_found"
    assert error.message == "Task not found"
    assert error.description == "Задача не найдена"
    assert error.request_id == "req-9"


def test_client_logs_non_2xx_completion_as_warning() -> None:
    """Log non-2xx responses as warning ``backend.request.completed`` events."""
    payload = {
        "error": True,
        "code": "not_found",
        "message": "Task not found",
        "description": "Задача не найдена",
        "request_id": "req-9",
    }
    fake_session = FakeSession(FakeResponse(404, payload))
    client = make_client(fake_session)

    with capture_logs() as logs:
        with pytest.raises(BackendApiError):
            asyncio.run(client.request("GET", "/tasks/1", telegram_id=123))

    assert len(logs) == 1
    record = logs[0]
    assert record["event"] == "backend.request.completed"
    assert record["log_level"] == "warning"
    assert record["method"] == "GET"
    assert record["path"] == "/tasks/1"
    assert record["status"] == 404
    assert record["request_id"] == "req-9"
    assert isinstance(record["duration_ms"], float)


def test_client_does_not_retry_non_idempotent_requests() -> None:
    payload = {
        "error": True,
        "code": "internal_error",
        "message": "Internal error",
        "description": "",
        "request_id": "req-2",
    }
    fake_session = FakeSession(FakeResponse(500, payload))
    client = make_client(fake_session)

    with pytest.raises(BackendApiError):
        asyncio.run(
            client.request(
                "POST",
                "/tasks",
                telegram_id=123,
                json_body={"title": "Task"},
            ),
        )

    assert len(fake_session.calls) == 1


def test_client_rejects_path_without_leading_slash() -> None:
    fake_session = FakeSession(FakeResponse(200, {}))
    client = make_client(fake_session)

    with pytest.raises(ValueError, match="must start with"):
        asyncio.run(client.request("GET", "tasks", telegram_id=123))

    assert fake_session.calls == []


def test_whoami_calls_auth_me() -> None:
    fake_session = FakeSession(FakeResponse(200, {"telegram_id": 123}))
    client = make_client(fake_session)

    assert asyncio.run(client.whoami(123)) == {"telegram_id": 123}

    method, url, _ = fake_session.calls[0]
    assert method == "GET"
    assert isinstance(url, URL)
    assert url.path == "/api/v1/auth/me"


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


def test_client_creates_session_lazily_and_closes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[RecordingSession] = []

    def session_factory(*, timeout: aiohttp.ClientTimeout) -> RecordingSession:
        session = RecordingSession(timeout)
        sessions.append(session)
        return session

    monkeypatch.setattr(
        "src.services.backend_client.aiohttp.ClientSession",
        session_factory,
    )

    client = BackendClient(
        "http://backend:8000/api/v1",
        SECRET,
        timeout_seconds=3.5,
        now=lambda: TIMESTAMP,
        nonce_factory=lambda: NONCE,
    )
    assert sessions == []

    asyncio.run(client.request("GET", "/tasks", telegram_id=123))
    assert len(sessions) == 1
    assert sessions[0].timeout.total == 3.5

    asyncio.run(client.close())
    assert sessions[0].closed is True


def test_client_does_not_close_injected_session() -> None:
    fake_session = FakeSession(FakeResponse(200, {}))
    client = make_client(fake_session)

    asyncio.run(client.close())

    assert fake_session.closed is False
