"""Composition factory for bot-initiated Telegram registration."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.bot_registration.service import BotRegistrationService
from backend.infrastructure.persistence.sqlalchemy.auth_repository import (
    SqlAlchemyAuthRepository,
)


def build_bot_registration_service(session: AsyncSession) -> BotRegistrationService:
    """
    Build the bot registration service for one request session.

    Purpose:
        Select the SQLAlchemy auth repository in the composition root while
        keeping the application layer free of concrete adapters.

    Args:
        session: Request-scoped async session owning the transaction.

    Returns:
        BotRegistrationService: Service wired over the supplied session.

    Notes:
        - Constructing the repository performs no I/O and opens no transaction.
        - The service does not commit; the request dependency owns the
          transaction boundary.
    """
    return BotRegistrationService(SqlAlchemyAuthRepository(session))
