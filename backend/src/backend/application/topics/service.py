"""Topic registration and read use cases."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from backend.application.ports.topics import TopicRepository
from backend.core.errors import ConflictError, UnauthorizedError
from backend.domain.entities import UserTopic
from backend.domain.enums import TopicIconColor, TopicName

_TOPIC_EXISTS = "Topic already exists"
_PROFILE_REQUIRED = "Authentication required"


class TopicService:
    """Coordinates user topic registration and listing."""

    def __init__(
        self,
        repository: TopicRepository,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """
        Initialize the service with its persistence and time ports.

        Purpose:
            Keep topic rules independent of request handling and make
            timestamps deterministic through an injectable clock.

        Args:
            repository: Persistence operations for user topics.
            clock: Current-time provider. Defaults to the current UTC time.

        Notes:
            - The service never commits; the request unit of work owns the
              transaction boundary.
        """
        self._repository = repository
        self._clock = clock if clock is not None else lambda: datetime.now(UTC)

    async def list(self, user_id: int) -> Sequence[UserTopic]:
        """
        List topics owned by a user.

        Purpose:
            Provide the authenticated user's registered Telegram topics.

        Args:
            user_id: Owner identifier.

        Returns:
            Sequence[UserTopic]: Owned topics in repository order.

        Notes:
            - Performs no writes and does not commit.
        """
        return await self._repository.list_topics(user_id)

    async def create(
        self,
        user_id: int,
        *,
        name: TopicName,
        chat_id: int,
        message_thread_id: int,
        icon_color: TopicIconColor | None,
        icon_custom_emoji_id: str | None,
    ) -> UserTopic:
        """
        Register a topic created by the external Telegram bot.

        Purpose:
            Resolve the user's profile, reject duplicate names, and persist
            the topic metadata in the current unit of work.

        Args:
            user_id: Owner identifier.
            name: One of the fixed topic names.
            chat_id: Telegram chat identifier; may be negative for groups.
            message_thread_id: Telegram forum topic thread identifier.
            icon_color: Optional allowed Bot API icon color.
            icon_custom_emoji_id: Optional numeric custom-emoji identifier.

        Returns:
            UserTopic: The flushed topic with its generated identifier.

        Raises:
            UnauthorizedError: If the user has no Telegram profile.
            ConflictError: If the user already registered this topic name or
                the Telegram thread is already registered.

        Notes:
            - The profile identifier is derived server-side, never from the
              request.
            - Flushes through the repository but does not commit.
        """
        profile_id = await self._repository.get_telegram_profile_id(user_id)
        if profile_id is None:
            raise UnauthorizedError(_PROFILE_REQUIRED)
        if await self._repository.get_topic_by_name(user_id, name.value) is not None:
            raise ConflictError(_TOPIC_EXISTS)
        now = self._clock()
        topic = UserTopic(
            user_id=user_id,
            telegram_profile_id=profile_id,
            name=name.value,
            chat_id=chat_id,
            message_thread_id=message_thread_id,
            icon_color=icon_color.value if icon_color is not None else None,
            icon_custom_emoji_id=icon_custom_emoji_id,
            created_at=now,
            updated_at=now,
        )
        return await self._repository.add_topic(topic)
