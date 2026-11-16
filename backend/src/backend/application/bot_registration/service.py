"""Bot-initiated Telegram registration use case."""

from __future__ import annotations

import structlog

from backend.application.ports.auth import AuthRepository
from backend.domain.auth.models import (
    BotRegistrationResult,
    TelegramUser,
)

logger = structlog.get_logger(__name__)


class BotRegistrationService:
    """Creates or returns a Telegram user identified by a verified bot request."""

    def __init__(self, repository: AuthRepository) -> None:
        """
        Initialize the service with its persistence port.

        Purpose:
            Bind registration to the caller's request-scoped repository and
            transaction boundary.

        Args:
            repository: Persistence operations for users and Telegram profiles.

        Notes:
            - The service never commits; the request unit of work owns the
              transaction boundary.
        """
        self._repository = repository

    async def register(
        self,
        telegram_id: int,
        *,
        first_name: str,
        last_name: str | None = None,
        username: str | None = None,
        language_code: str | None = None,
        is_premium: bool = False,
        is_bot: bool | None = None,
        added_to_attachment_menu: bool | None = None,
        allows_write_to_pm: bool | None = None,
        photo_url: str | None = None,
    ) -> BotRegistrationResult:
        """
        Create a user/profile pair or return the existing identity.

        Purpose:
            Let the external bot complete its first ``/start`` without
            weakening the strict user lookup used by other bot-HMAC routes.

        Args:
            telegram_id: Verified Telegram identity from the HMAC header.
            first_name: Telegram first name.
            last_name: Optional Telegram last name.
            username: Optional Telegram username.
            language_code: Optional Telegram language code.
            is_premium: Telegram Premium flag.
            is_bot: Telegram bot flag; the route rejects ``True``.
            added_to_attachment_menu: Optional Telegram attachment-menu flag.
            allows_write_to_pm: Optional Telegram messaging permission.
            photo_url: Optional Telegram profile photo URL.

        Returns:
            BotRegistrationResult: Existing or newly created identity and
                whether it was created by this call.

        Notes:
            - Acquires the Telegram advisory lock before the identity lookup.
            - Existing profiles are returned unchanged.
            - New profiles get ``timezone='UTC'`` from the user default and
              ``bot_api_version=None``.
            - Flushes through the repository but does not commit.
            - Logs only identifiers and the new/existing flag.
        """
        await self._repository.acquire_telegram_lock(telegram_id)
        identity = await self._repository.get_identity_by_telegram_id(telegram_id)
        if identity is not None:
            logger.info(
                "bot.registration.completed",
                telegram_id=telegram_id,
                user_id=identity.user.id,
                is_new=False,
            )
            return BotRegistrationResult(identity=identity, is_new=False)

        data = TelegramUser(
            id=telegram_id,
            first_name=first_name,
            last_name=last_name,
            username=username,
            language_code=language_code,
            is_premium=is_premium,
            is_bot=is_bot,
            added_to_attachment_menu=added_to_attachment_menu,
            allows_write_to_pm=allows_write_to_pm,
            photo_url=photo_url,
        )
        identity = await self._repository.create_user_with_profile(
            data,
            bot_api_version=None,
        )
        logger.info(
            "bot.registration.completed",
            telegram_id=telegram_id,
            user_id=identity.user.id,
            is_new=True,
        )
        return BotRegistrationResult(identity=identity, is_new=True)
