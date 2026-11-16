"""SQLAlchemy implementation of the user-topic persistence port."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.errors import ConflictError
from backend.domain.entities import UserTopic
from backend.infrastructure.persistence.sqlalchemy.mappers import topic_to_entity
from backend.models.telegram_profile import TelegramProfile as TelegramProfileRow
from backend.models.user_topic import UserTopic as UserTopicRow

_USER_NAME_CONSTRAINT = "uq_user_topics_user_id_name"
_THREAD_CONSTRAINT = "uq_user_topics_chat_id_message_thread_id"
_TOPIC_EXISTS = "Topic already exists"
_THREAD_EXISTS = "Telegram thread already registered"


class SqlAlchemyTopicRepository:
    """SQLAlchemy implementation of the user-topic persistence contract."""

    def __init__(self, session: AsyncSession) -> None:
        """
        Initialize the topic adapter with a request-scoped session.

        Purpose:
            Bind topic reads and writes to the caller's unit of work.

        Args:
            session: Async SQLAlchemy session owned by the caller.

        Notes:
            - The adapter never closes the session or commits; the caller
              controls the transaction boundary.
        """
        self._session = session

    async def get_telegram_profile_id(self, user_id: int) -> int | None:
        """
        Load the Telegram profile identifier of a user.

        Purpose:
            Bind a topic to the profile of the authenticated user without
            trusting a profile identifier from the request.

        Args:
            user_id: Owner identifier.

        Returns:
            int | None: The linked profile identifier, or ``None`` when the
                user has no profile.

        Notes:
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(TelegramProfileRow.id).where(
                TelegramProfileRow.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_topic_by_name(self, user_id: int, name: str) -> UserTopic | None:
        """
        Load one owned topic by its fixed name.

        Purpose:
            Reject duplicate registration before the insert.

        Args:
            user_id: Owner identifier.
            name: Topic name from the fixed enum.

        Returns:
            UserTopic | None: The matching topic, or ``None``.

        Notes:
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(UserTopicRow).where(
                UserTopicRow.user_id == user_id,
                UserTopicRow.name == name,
            )
        )
        row = result.scalar_one_or_none()
        return topic_to_entity(row) if row is not None else None

    async def list_topics(self, user_id: int) -> Sequence[UserTopic]:
        """
        List owned topics in stable name/id order.

        Purpose:
            Feed the authenticated user's topic list.

        Args:
            user_id: Owner identifier.

        Returns:
            Sequence[UserTopic]: The user's topics ordered by ``(name, id)``.

        Notes:
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(UserTopicRow)
            .where(UserTopicRow.user_id == user_id)
            .order_by(UserTopicRow.name, UserTopicRow.id)
        )
        return [topic_to_entity(row) for row in result.scalars().all()]

    async def add_topic(self, topic: UserTopic) -> UserTopic:
        """
        Persist a new topic.

        Purpose:
            Store a validated topic in the current unit of work.

        Args:
            topic: Domain topic to insert.

        Returns:
            UserTopic: The flushed topic with its generated identifier.

        Raises:
            ConflictError: If the user already registered this topic name or
                the Telegram thread is already registered.

        Notes:
            - Inserts a fresh ORM row inside a savepoint and never copies the
              transient domain identifier, so the database identity generates
              the key.
            - Translates the two table unique-constraint violations into
              conflicts; other integrity errors propagate unchanged.
            - Flushes but does not commit.
        """
        row = _new_topic_row(topic)
        try:
            async with self._session.begin_nested():
                self._session.add(row)
                await self._session.flush()
        except IntegrityError as exc:
            constraint = getattr(exc.driver_exception, "constraint_name", None)
            if constraint == _USER_NAME_CONSTRAINT:
                raise ConflictError(_TOPIC_EXISTS) from exc
            if constraint == _THREAD_CONSTRAINT:
                raise ConflictError(_THREAD_EXISTS) from exc
            raise
        return topic_to_entity(row)


def _new_topic_row(topic: UserTopic) -> UserTopicRow:
    """
    Build a fresh ORM topic row from a domain topic.

    Purpose:
        Insert new topics without copying the transient domain identifier, so
        PostgreSQL can generate the primary key.

    Args:
        topic: Domain topic to insert.

    Returns:
        UserTopicRow: A transient ORM row populated with persisted fields.

    Notes:
        - The returned row is not added to a session and has no identifier.
    """
    return UserTopicRow(
        user_id=topic.user_id,
        telegram_profile_id=topic.telegram_profile_id,
        name=topic.name,
        chat_id=topic.chat_id,
        message_thread_id=topic.message_thread_id,
        icon_color=topic.icon_color,
        icon_custom_emoji_id=topic.icon_custom_emoji_id,
        created_at=topic.created_at,
        updated_at=topic.updated_at,
    )
