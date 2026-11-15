"""Persistence port for user Telegram forum topics."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from backend.domain.entities import UserTopic


class TopicRepository(Protocol):
    """
    Persistence contract for user-owned Telegram forum topics.

    Purpose:
        Keep topic registration and reads independent of SQLAlchemy while
        exposing the profile lookup needed to bind a topic to its profile.

    Notes:
        - Implementations flush pending changes but never commit; the request
          unit of work owns the transaction boundary.
    """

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
        ...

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
        ...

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
        ...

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
            - Implementations must translate the name and Telegram-thread
              unique violations into ``ConflictError``.
            - Flushes but does not commit.
        """
        ...
