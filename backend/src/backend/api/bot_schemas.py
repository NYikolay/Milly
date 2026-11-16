"""Pydantic request and response schemas for bot-only routes."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.api.auth.schemas import UserResponse


class BotRegistrationRequest(BaseModel):
    """Telegram profile payload supplied by the external bot."""

    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(min_length=1, max_length=64)
    last_name: str | None = Field(default=None, max_length=64)
    username: str | None = Field(default=None, max_length=32)
    language_code: str | None = Field(default=None, max_length=16)
    is_premium: bool = False
    is_bot: bool | None = None
    added_to_attachment_menu: bool | None = None
    allows_write_to_pm: bool | None = None
    photo_url: str | None = None

    @field_validator("is_bot")
    @classmethod
    def _reject_bot_accounts(cls, value: bool | None) -> bool | None:
        """
        Reject bot accounts in the registration payload.

        Purpose:
            Keep bot registration limited to human Telegram users even if a
            caller constructs the payload manually.

        Args:
            value: Telegram bot flag.

        Returns:
            bool | None: The unchanged flag when it is not ``True``.

        Raises:
            ValueError: If the payload claims to be a bot.
        """
        if value is True:
            raise ValueError("Bot accounts cannot be registered")
        return value


class BotRegistrationResponse(BaseModel):
    """Result of a bot-initiated registration."""

    is_new: bool
    user: UserResponse
