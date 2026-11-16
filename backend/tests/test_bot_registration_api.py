from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from backend.api.deps import get_bot_principal, get_bot_registration_service
from backend.domain.auth.models import (
    BotPrincipal,
    BotRegistrationResult,
    TelegramIdentity,
)
from backend.domain.entities import TelegramProfile, User

NOW = datetime(2026, 11, 16, 10, 0, tzinfo=UTC)
TELEGRAM_ID = 123456789


def _identity() -> TelegramIdentity:
    """Build a persisted identity for the registration service double."""
    user = User(id=7, timezone="UTC", created_at=NOW, updated_at=NOW)
    profile = TelegramProfile(
        id=11,
        user_id=7,
        telegram_id=TELEGRAM_ID,
        first_name="Иван",
        last_name="Петров",
        username="ivan",
        language_code="ru",
        is_premium=False,
    )
    user.telegram_profile = profile
    return TelegramIdentity(user=user, profile=profile)


class FakeBotRegistrationService:
    """Registration service double recording calls and returning a result."""

    def __init__(self, result: BotRegistrationResult) -> None:
        """Store the prepared result and initialize call recording."""
        self.result = result
        self.calls: list[dict[str, Any]] = []

    async def register(self, telegram_id: int, **kwargs: Any) -> BotRegistrationResult:
        """Record the registration arguments and return the prepared result."""
        self.calls.append({"telegram_id": telegram_id, **kwargs})
        return self.result


@pytest.fixture
def fake_registration_service() -> FakeBotRegistrationService:
    """Build a fake service that reports a newly created user."""
    return FakeBotRegistrationService(BotRegistrationResult(identity=_identity(), is_new=True))


@pytest.fixture
async def registration_client(
    app: FastAPI,
    fake_registration_service: FakeBotRegistrationService,
) -> AsyncIterator[AsyncClient]:
    """Yield a client with a verified bot principal and fake service."""
    app.dependency_overrides[get_bot_principal] = lambda: BotPrincipal(
        telegram_id=TELEGRAM_ID,
        nonce="nonce",
        timestamp=1,
    )
    app.dependency_overrides[get_bot_registration_service] = lambda: fake_registration_service
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_register_new_user_returns_is_new_true(
    registration_client: AsyncClient,
    fake_registration_service: FakeBotRegistrationService,
) -> None:
    """Create a new profile and return the existing user response shape."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={
            "first_name": "Иван",
            "last_name": "Петров",
            "username": "ivan",
            "language_code": "ru",
            "is_premium": False,
            "is_bot": False,
            "added_to_attachment_menu": None,
            "allows_write_to_pm": None,
            "photo_url": None,
        },
    )

    assert response.status_code == 200
    assert "set-cookie" not in response.headers
    payload = response.json()
    assert set(payload) == {"is_new", "user"}
    assert payload["is_new"] is True
    assert payload["user"]["timezone"] == "UTC"
    assert payload["user"]["telegram_profile"]["telegram_id"] == TELEGRAM_ID
    assert payload["user"]["telegram_profile"]["bot_api_version"] is None
    call = fake_registration_service.calls[0]
    assert call["telegram_id"] == TELEGRAM_ID
    assert call["first_name"] == "Иван"
    assert call["last_name"] == "Петров"
    assert call["username"] == "ivan"
    assert call["language_code"] == "ru"
    assert call["is_premium"] is False
    assert call["is_bot"] is False
    assert call["added_to_attachment_menu"] is None
    assert call["allows_write_to_pm"] is None
    assert call["photo_url"] is None


async def test_register_existing_user_returns_is_new_false(
    app: FastAPI,
    registration_client: AsyncClient,
) -> None:
    """Report an existing user without changing the response shape."""
    service = FakeBotRegistrationService(BotRegistrationResult(identity=_identity(), is_new=False))
    app.dependency_overrides[get_bot_registration_service] = lambda: service

    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={"first_name": "Иван"},
    )

    assert response.status_code == 200
    assert response.json()["is_new"] is False


async def test_is_bot_true_is_rejected(
    registration_client: AsyncClient,
    fake_registration_service: FakeBotRegistrationService,
) -> None:
    """Reject an attempt to register a bot account."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={"first_name": "Бот", "is_bot": True},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert fake_registration_service.calls == []


@pytest.mark.parametrize(
    ("body_field", "value"),
    [
        ("telegram_id", 999),
        ("timezone", "Europe/Moscow"),
        ("bot_api_version", "9.4"),
    ],
)
async def test_forbidden_body_field_is_rejected(
    registration_client: AsyncClient,
    fake_registration_service: FakeBotRegistrationService,
    body_field: str,
    value: object,
) -> None:
    """Reject identity fields that are not part of the signed request body."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={"first_name": "Иван", body_field: value},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert fake_registration_service.calls == []


async def test_empty_first_name_is_rejected(registration_client: AsyncClient) -> None:
    """Reject a profile with an empty first name."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={"first_name": ""},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


async def test_first_name_is_required(registration_client: AsyncClient) -> None:
    """Reject a profile without a first name."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


async def test_missing_bot_headers_returns_401(app: FastAPI) -> None:
    """Reject an unauthenticated registration request before the service runs."""
    app.dependency_overrides.clear()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/bot/registrations",
            json={"first_name": "Иван"},
        )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_unconfigured_verifier_returns_503(app: FastAPI) -> None:
    """Report missing bot configuration when signed headers are present."""
    app.dependency_overrides.clear()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/bot/registrations",
            json={"first_name": "Иван"},
            headers={
                "X-Bot-Telegram-Id": str(TELEGRAM_ID),
                "X-Bot-Timestamp": "1",
                "X-Bot-Nonce": "nonce",
                "X-Bot-Signature": "v1=" + "0" * 64,
            },
        )

    assert response.status_code == 503
    assert response.json()["code"] == "auth_not_configured"
