"""SQLAlchemy implementation of the account persistence port."""

from __future__ import annotations

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.ports.task_management import TelegramDeliveryTarget
from backend.domain.enums import TopicName
from backend.models.telegram_profile import TelegramProfile as TelegramProfileRow
from backend.models.user import User as UserRow
from backend.models.user_topic import UserTopic as UserTopicRow


class SqlAlchemyAccountRepository:
    """SQLAlchemy implementation of the account persistence contract."""

    def __init__(self, session: AsyncSession) -> None:
        """
        Initialize the account adapter with a request-scoped session.

        Purpose:
            Bind account reads to the caller's unit of work.

        Args:
            session: Async SQLAlchemy session owned by the caller.

        Notes:
            - The adapter never closes the session or commits; the caller
              controls the transaction boundary.
        """
        self._session = session

    async def get_user_timezone(self, user_id: int) -> str | None:
        """
        Load the IANA timezone of a user.

        Purpose:
            Convert a local task-list date into UTC day bounds, compute
            scheduled reminder slots, and render reminder text in the user's
            current timezone without depending on the auth layer.

        Args:
            user_id: Owner identifier.

        Returns:
            str | None: The stored timezone name, or ``None`` when the user is
                missing.

        Notes:
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(select(UserRow.timezone).where(UserRow.id == user_id))
        return result.scalar_one_or_none()

    async def get_reminder_delivery_target(
        self,
        user_id: int,
    ) -> TelegramDeliveryTarget | None:
        """
        Resolve where reminder messages for a user must be delivered.

        Purpose:
            Prefer the registered reminder forum topic and fall back to the
            linked Telegram profile chat when the user has no topic.

        Args:
            user_id: Internal user identifier.

        Returns:
            TelegramDeliveryTarget | None: The reminder topic target, the
                profile chat target without a thread, or ``None`` when the user
                has no Telegram profile.

        Notes:
            - Resolves the topic and profile in one outer join.
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(
                UserTopicRow.chat_id,
                UserTopicRow.message_thread_id,
                TelegramProfileRow.telegram_id,
            )
            .select_from(TelegramProfileRow)
            .outerjoin(
                UserTopicRow,
                and_(
                    UserTopicRow.user_id == TelegramProfileRow.user_id,
                    UserTopicRow.name == TopicName.REMINDER.value,
                ),
            )
            .where(TelegramProfileRow.user_id == user_id)
        )
        row = result.one_or_none()
        if row is None:
            return None
        topic_chat_id, message_thread_id, telegram_id = row
        if topic_chat_id is not None and message_thread_id is not None:
            return TelegramDeliveryTarget(
                chat_id=topic_chat_id,
                message_thread_id=message_thread_id,
            )
        return TelegramDeliveryTarget(chat_id=telegram_id)
