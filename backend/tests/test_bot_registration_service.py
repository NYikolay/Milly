from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

from backend.application.bot_registration.service import BotRegistrationService
from backend.application.ports.auth import AuthRepository
from backend.domain.auth.models import TelegramIdentity, TelegramUser
from backend.domain.entities import TelegramProfile, User

NOW = datetime(2026, 11, 16, 10, 0, tzinfo=UTC)
TELEGRAM_ID = 123456789


def make_identity() -> TelegramIdentity:
    """Build a persisted user/profile pair for service assertions."""
    user = User(id=7, timezone="UTC", created_at=NOW, updated_at=NOW)
    profile = TelegramProfile(
        id=11,
        user_id=7,
        telegram_id=TELEGRAM_ID,
        first_name="Иван",
    )
    user.telegram_profile = profile
    return TelegramIdentity(user=user, profile=profile)


def make_repository() -> AsyncMock:
    """Build an async repository double constrained to the auth port."""
    return AsyncMock(spec=AuthRepository)


async def test_register_new_user_creates_user_and_profile() -> None:
    """Create a user/profile pair when the Telegram identity is unknown."""
    repository = make_repository()
    repository.get_identity_by_telegram_id.return_value = None
    repository.create_user_with_profile.return_value = make_identity()
    service = BotRegistrationService(repository)

    result = await service.register(
        TELEGRAM_ID,
        first_name="Иван",
        last_name="Петров",
        username="ivan",
        language_code="ru",
        is_premium=True,
        is_bot=False,
        added_to_attachment_menu=True,
        allows_write_to_pm=None,
        photo_url=None,
    )

    assert result.is_new is True
    assert result.identity.profile.telegram_id == TELEGRAM_ID
    repository.acquire_telegram_lock.assert_awaited_once_with(TELEGRAM_ID)
    repository.get_identity_by_telegram_id.assert_awaited_once_with(TELEGRAM_ID)
    data = repository.create_user_with_profile.await_args.args[0]
    assert data == TelegramUser(
        id=TELEGRAM_ID,
        first_name="Иван",
        last_name="Петров",
        username="ivan",
        language_code="ru",
        is_premium=True,
        is_bot=False,
        added_to_attachment_menu=True,
        allows_write_to_pm=None,
        photo_url=None,
    )
    assert repository.create_user_with_profile.await_args.kwargs == {"bot_api_version": None}


async def test_register_existing_user_returns_is_new_false() -> None:
    """Return the existing identity without creating or updating anything."""
    repository = make_repository()
    identity = make_identity()
    repository.get_identity_by_telegram_id.return_value = identity
    service = BotRegistrationService(repository)

    result = await service.register(TELEGRAM_ID, first_name="Другое имя")

    assert result.is_new is False
    assert result.identity is identity
    repository.acquire_telegram_lock.assert_awaited_once_with(TELEGRAM_ID)
    repository.create_user_with_profile.assert_not_awaited()
    repository.update_profile.assert_not_awaited()


async def test_register_acquires_lock_before_identity_lookup() -> None:
    """Serialize concurrent registrations before reading the identity."""
    calls: list[tuple[str, int]] = []

    class RecordingRepository:
        """Repository double recording the registration call order."""

        async def acquire_telegram_lock(self, telegram_id: int) -> None:
            """Record the advisory lock acquisition."""
            calls.append(("lock", telegram_id))

        async def get_identity_by_telegram_id(
            self,
            telegram_id: int,
        ) -> TelegramIdentity | None:
            """Record the identity lookup and return no identity."""
            calls.append(("lookup", telegram_id))
            return None

        async def create_user_with_profile(
            self,
            data: TelegramUser,
            *,
            bot_api_version: str | None = None,
        ) -> TelegramIdentity:
            """Record the create and return a prepared identity."""
            calls.append(("create", data.id))
            return make_identity()

    service = BotRegistrationService(RecordingRepository())  # type: ignore[arg-type]

    await service.register(TELEGRAM_ID, first_name="Иван")

    assert calls == [
        ("lock", TELEGRAM_ID),
        ("lookup", TELEGRAM_ID),
        ("create", TELEGRAM_ID),
    ]
