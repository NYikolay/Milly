"""Tests for the JWT/HMAC access dependency integration."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import backend.api.deps as deps
from backend.api.deps import BotPrincipalDep, CurrentAccessDep, get_auth_service
from backend.core.config import Settings
from backend.domain.auth.models import BotPrincipal
from backend.domain.entities import TelegramProfile, User
from backend.infrastructure.auth.bot_hmac import (
    HmacBotRequestVerifier,
    build_canonical_string,
    build_signature,
)
from backend.infrastructure.auth.tokens import create_access_token
from backend.main import create_app
from tests.logging_helpers import LogRecorder

SECRET = "test-bot-secret-0123456789abcdef0123456789abcdef"
TELEGRAM_ID = 123456789
NONCE = "abcdef0123456789abcdef0123456789"
NOW = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)
TIMESTAMP = int(NOW.timestamp())


class FakeBotVerifier:
    """Bot request verifier double returning a prepared principal."""

    def __init__(self, principal: BotPrincipal) -> None:
        """Store the principal returned from verification calls."""
        self.principal = principal
        self.calls: list[dict[str, object]] = []

    async def verify(self, **kwargs: object) -> BotPrincipal:
        """Record the verifier arguments and return the prepared principal."""
        self.calls.append(kwargs)
        return self.principal


class FakeAuthService:
    """Auth service double returning a prepared user and recording lookups."""

    def __init__(self, user: User | None) -> None:
        """Store the prepared user and initialize lookup tracking."""
        self.user = user
        self.telegram_ids: list[int] = []
        self.user_ids: list[int] = []

    async def get_user_by_telegram_id(self, telegram_id: int) -> User | None:
        """Record a Telegram identity lookup and return the prepared user."""
        self.telegram_ids.append(telegram_id)
        return self.user

    async def get_user(self, user_id: int) -> User | None:
        """Record a user lookup and return the prepared user."""
        self.user_ids.append(user_id)
        return self.user


class FakeNonceStore:
    """Nonce store double accepting every nonce and recording calls."""

    def __init__(self) -> None:
        """Initialize the recorded consume calls."""
        self.calls: list[tuple[int, str, int]] = []

    async def consume(self, *, telegram_id: int, nonce: str, ttl_seconds: int) -> bool:
        """Record the nonce consumption and report a fresh nonce."""
        self.calls.append((telegram_id, nonce, ttl_seconds))
        return True


async def principal_route(principal: CurrentAccessDep) -> dict[str, object]:
    """Return the resolved principal identity and authentication method."""
    return {"user_id": principal.user_id, "auth_method": principal.auth_method}


async def bot_principal_route(principal: BotPrincipalDep) -> dict[str, object]:
    """Return the verified bot identity without resolving an application user."""
    return {"telegram_id": principal.telegram_id, "nonce": principal.nonce}


async def echo_route(
    principal: CurrentAccessDep,
    payload: dict[str, str],
) -> dict[str, object]:
    """Return the resolved user and a field from the parsed request body."""
    return {"user_id": principal.user_id, "title": payload["title"]}


def make_settings() -> Settings:
    """Build deterministic settings with a JWT secret and no rate limiting."""
    return Settings(
        _env_file=None,
        log_json=False,
        rate_limit_enabled=False,
        auth_jwt_secret="a" * 32,
    )


def make_user() -> User:
    """Build a user fixture with a non-``None`` Telegram profile."""
    user = User(id=7, timezone="UTC", created_at=NOW, updated_at=NOW)
    user.telegram_profile = TelegramProfile(
        id=10,
        user_id=7,
        telegram_id=TELEGRAM_ID,
        first_name="Ivan",
    )
    return user


def make_test_app(
    settings: Settings,
    *,
    user: User | None,
    verifier: object | None,
) -> tuple[FastAPI, FakeAuthService]:
    """Build an app with the fake auth service and the supplied bot verifier."""
    app = create_app(settings)
    service = FakeAuthService(user)
    app.dependency_overrides[get_auth_service] = lambda: service
    app.state.bot_request_verifier = verifier
    app.add_api_route("/_test/principal", principal_route, methods=["GET"])
    app.add_api_route("/_test/bot-principal", bot_principal_route, methods=["GET"])
    app.add_api_route("/_test/echo", echo_route, methods=["POST"])
    return app, service


def bot_headers(
    *,
    method: str = "GET",
    raw_path: str = "/_test/principal",
    raw_query: str = "",
    body: bytes = b"",
    telegram_id: int = TELEGRAM_ID,
    timestamp: int = TIMESTAMP,
    nonce: str = NONCE,
) -> dict[str, str]:
    """Build a complete, correctly signed set of bot authentication headers."""
    canonical = build_canonical_string(
        method=method,
        raw_path=raw_path,
        raw_query=raw_query,
        telegram_id=telegram_id,
        timestamp=timestamp,
        nonce=nonce,
        body_sha256=hashlib.sha256(body).hexdigest(),
    )
    return {
        "X-Bot-Telegram-Id": str(telegram_id),
        "X-Bot-Timestamp": str(timestamp),
        "X-Bot-Nonce": nonce,
        "X-Bot-Signature": f"v1={build_signature(SECRET, canonical)}",
    }


def make_hmac_verifier(store: FakeNonceStore) -> HmacBotRequestVerifier:
    """Build a real HMAC verifier using the deterministic test clock."""
    return HmacBotRequestVerifier(
        secret=SECRET,
        max_clock_skew_seconds=60,
        nonce_store=store,
        clock=lambda: NOW,
    )


async def test_bot_headers_resolve_principal() -> None:
    """Resolve a bot principal and pass the canonical request fields through."""
    settings = make_settings()
    fake_verifier = FakeBotVerifier(
        BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
    )
    app, service = make_test_app(settings, user=make_user(), verifier=fake_verifier)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/principal?limit=5",
            headers=bot_headers(raw_query="limit=5"),
        )

    assert response.status_code == 200
    assert response.json() == {"user_id": 7, "auth_method": "bot_hmac"}
    assert service.telegram_ids == [TELEGRAM_ID]
    call = fake_verifier.calls[0]
    assert call["method"] == "GET"
    assert call["raw_path"] == "/_test/principal"
    assert call["raw_query"] == "limit=5"
    assert call["telegram_id"] == TELEGRAM_ID
    assert call["body_sha256"] == hashlib.sha256(b"").hexdigest()
    body_sha256 = call["body_sha256"]
    assert isinstance(body_sha256, str)
    assert len(body_sha256) == 64


async def test_bot_principal_route_skips_user_lookup() -> None:
    """Verify the signature and return the principal without a user query."""
    principal = BotPrincipal(
        telegram_id=TELEGRAM_ID,
        nonce=NONCE,
        timestamp=TIMESTAMP,
    )
    app, service = make_test_app(
        make_settings(),
        user=None,
        verifier=FakeBotVerifier(principal),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/bot-principal",
            headers=bot_headers(raw_path="/_test/bot-principal"),
        )

    assert response.status_code == 200
    assert response.json() == {"telegram_id": TELEGRAM_ID, "nonce": NONCE}
    assert service.telegram_ids == []
    assert service.user_ids == []


async def test_bot_principal_route_requires_headers() -> None:
    """Reject a request without any bot authentication header."""
    app, _ = make_test_app(
        make_settings(),
        user=None,
        verifier=FakeBotVerifier(
            BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
        ),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/bot-principal")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_bot_principal_route_rejects_partial_headers() -> None:
    """Reject a request carrying only part of the bot header set."""
    app, _ = make_test_app(
        make_settings(),
        user=None,
        verifier=FakeBotVerifier(
            BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
        ),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/bot-principal",
            headers={"X-Bot-Telegram-Id": str(TELEGRAM_ID)},
        )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_bot_principal_route_requires_configured_verifier() -> None:
    """Report missing bot configuration when all headers are present."""
    app, _ = make_test_app(make_settings(), user=None, verifier=None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/bot-principal",
            headers=bot_headers(raw_path="/_test/bot-principal"),
        )

    assert response.status_code == 503
    assert response.json()["code"] == "auth_not_configured"


async def test_bot_principal_route_checks_header_completeness_before_config() -> None:
    """Return 401 for partial headers even when the verifier is unconfigured."""
    app, _ = make_test_app(make_settings(), user=None, verifier=None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/bot-principal",
            headers={"X-Bot-Telegram-Id": str(TELEGRAM_ID)},
        )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_bot_principal_route_rejects_invalid_signature() -> None:
    """Reject a header set whose HMAC signature does not match."""
    app, _ = make_test_app(
        make_settings(),
        user=None,
        verifier=make_hmac_verifier(FakeNonceStore()),
    )
    headers = bot_headers(raw_path="/_test/bot-principal")
    headers["X-Bot-Signature"] = "v1=" + "0" * 64

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/bot-principal", headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_bot_headers_reach_existing_auth_me_route() -> None:
    """Authenticate the existing ``/auth/me`` route through bot headers."""
    settings = make_settings()
    fake_verifier = FakeBotVerifier(
        BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
    )
    app, service = make_test_app(settings, user=make_user(), verifier=fake_verifier)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers=bot_headers(raw_path="/api/v1/auth/me"),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["id"] == 7
    assert payload["telegram_profile"]["telegram_id"] == TELEGRAM_ID
    assert service.user_ids == [7]


async def test_bot_headers_unknown_telegram_id_is_401(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a signed bot request for a Telegram identity without a user."""
    recorder = LogRecorder()
    monkeypatch.setattr(deps, "logger", recorder)
    settings = make_settings()
    fake_verifier = FakeBotVerifier(
        BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
    )
    app, service = make_test_app(settings, user=None, verifier=fake_verifier)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/principal", headers=bot_headers())

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert service.telegram_ids == [TELEGRAM_ID]
    assert service.user_ids == []
    assert recorder.calls == [
        (
            "warning",
            "auth.bot_request.rejected",
            {"reason": "unknown_telegram_id", "telegram_id": TELEGRAM_ID},
        )
    ]


async def test_bearer_jwt_still_resolves_principal() -> None:
    """Resolve a JWT principal without invoking the bot verifier."""
    settings = make_settings()
    fake_verifier = FakeBotVerifier(
        BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
    )
    app, service = make_test_app(settings, user=make_user(), verifier=fake_verifier)
    token, _ = create_access_token(7, 11, 7007, settings=settings, now=datetime.now(UTC))

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/principal",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert response.json() == {"user_id": 7, "auth_method": "jwt"}
    assert fake_verifier.calls == []
    assert service.telegram_ids == []


async def test_bearer_and_bot_headers_together_are_401(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a request that presents both authentication schemes."""
    recorder = LogRecorder()
    monkeypatch.setattr(deps, "logger", recorder)
    settings = make_settings()
    fake_verifier = FakeBotVerifier(
        BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
    )
    app, _ = make_test_app(settings, user=make_user(), verifier=fake_verifier)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/principal",
            headers={**bot_headers(), "Authorization": "Bearer whatever"},
        )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert fake_verifier.calls == []
    assert recorder.calls == [
        (
            "warning",
            "auth.bot_request.rejected",
            {"reason": "ambiguous_credentials"},
        )
    ]


@pytest.mark.parametrize(
    "headers",
    [
        {"x-bot-telegram-id": str(TELEGRAM_ID)},
        {
            "x-bot-telegram-id": str(TELEGRAM_ID),
            "x-bot-timestamp": str(TIMESTAMP),
        },
    ],
)
async def test_incomplete_bot_headers_are_401(
    headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a partial set of bot headers as a missing-header request."""
    recorder = LogRecorder()
    monkeypatch.setattr(deps, "logger", recorder)
    settings = make_settings()
    fake_verifier = FakeBotVerifier(
        BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
    )
    app, _ = make_test_app(settings, user=make_user(), verifier=fake_verifier)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/principal", headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "HMAC"
    assert recorder.calls == [
        (
            "warning",
            "auth.bot_request.rejected",
            {"reason": "missing_headers"},
        )
    ]


@pytest.mark.parametrize(
    ("header", "expected_fields"),
    [
        ("X-Bot-Telegram-Id", {}),
        ("X-Bot-Timestamp", {"telegram_id": TELEGRAM_ID}),
    ],
)
async def test_malformed_bot_numeric_header_is_logged(
    header: str,
    expected_fields: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log malformed numeric headers and the parsed Telegram id when available."""
    recorder = LogRecorder()
    monkeypatch.setattr(deps, "logger", recorder)
    settings = make_settings()
    fake_verifier = FakeBotVerifier(
        BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
    )
    app, _ = make_test_app(settings, user=make_user(), verifier=fake_verifier)
    headers = {**bot_headers(), header: "not-a-number"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/principal", headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "HMAC"
    assert fake_verifier.calls == []
    assert recorder.calls == [
        (
            "warning",
            "auth.bot_request.rejected",
            {"reason": "malformed_headers", **expected_fields},
        )
    ]


async def test_oversized_bot_telegram_id_is_401() -> None:
    """Reject an overlong Telegram id header instead of failing with a 500."""
    settings = make_settings()
    fake_verifier = FakeBotVerifier(
        BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
    )
    app, _ = make_test_app(settings, user=make_user(), verifier=fake_verifier)
    headers = {**bot_headers(), "X-Bot-Telegram-Id": "1" * 4301}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/principal", headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "HMAC"
    assert fake_verifier.calls == []


async def test_missing_credentials_are_401(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject a request without any credentials using the Bearer challenge."""
    recorder = LogRecorder()
    monkeypatch.setattr(deps, "logger", recorder)
    settings = make_settings()
    app, _ = make_test_app(settings, user=make_user(), verifier=None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/principal")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"
    assert recorder.calls == []


async def test_missing_bot_verifier_is_503() -> None:
    """Report missing bot authentication configuration as a 503."""
    settings = make_settings()
    app, _ = make_test_app(settings, user=make_user(), verifier=None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/principal", headers=bot_headers())

    assert response.status_code == 503
    assert response.json()["code"] == "auth_not_configured"


async def test_malformed_bot_headers_without_verifier_are_503() -> None:
    """Check bot configuration before parsing complete but malformed headers."""
    settings = make_settings()
    app, _ = make_test_app(settings, user=make_user(), verifier=None)
    headers = {
        **bot_headers(),
        "X-Bot-Telegram-Id": "not-a-number",
        "X-Bot-Timestamp": "not-a-number",
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/principal", headers=headers)

    assert response.status_code == 503
    assert response.json()["code"] == "auth_not_configured"


async def test_bot_post_body_is_hashed_before_verification() -> None:
    """Hash the exact request body and leave it readable for the route."""
    settings = make_settings()
    store = FakeNonceStore()
    verifier = make_hmac_verifier(store)
    app, service = make_test_app(settings, user=make_user(), verifier=verifier)
    body = b'{"title":"Buy milk"}'
    headers = bot_headers(
        method="POST",
        raw_path="/_test/echo",
        body=body,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/_test/echo",
            content=body,
            headers={**headers, "Content-Type": "application/json"},
        )

    assert response.status_code == 200
    assert response.json() == {"user_id": 7, "title": "Buy milk"}
    assert store.calls == [(TELEGRAM_ID, NONCE, 121)]
    assert service.telegram_ids == [TELEGRAM_ID]
