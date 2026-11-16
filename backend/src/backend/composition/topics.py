"""Composition factory for user-topic application services."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.topics.service import TopicService
from backend.infrastructure.persistence.sqlalchemy.topic_repository import (
    SqlAlchemyTopicRepository,
)

Clock = Callable[[], datetime]


def build_topic_service(
    session: AsyncSession,
    *,
    clock: Clock | None = None,
) -> TopicService:
    """
    Build the topic service for one request session.

    Purpose:
        Select the SQLAlchemy topic adapter and bind the service to the
        caller's transaction.

    Args:
        session: Request-scoped async session owning the transaction.
        clock: Current-time provider. Defaults to the service UTC clock.

    Returns:
        TopicService: Topic service wired over the supplied session.

    Notes:
        - Constructing the adapter performs no I/O and opens no transaction.
        - The service does not commit; the request dependency owns the
          transaction boundary.
    """
    return TopicService(SqlAlchemyTopicRepository(session), clock=clock)
