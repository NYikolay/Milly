from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base
from backend.domain.enums import TopicIconColor, TopicName

_NAME_CHECK = f"name IN ({', '.join(repr(item.value) for item in TopicName)})"
_ICON_COLOR_CHECK = (
    f"icon_color IS NULL OR icon_color IN ({', '.join(str(item.value) for item in TopicIconColor)})"
)


class UserTopic(Base):
    """Telegram forum topic registered for a user and profile."""

    __tablename__ = "user_topics"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_user_topics_user_id_name"),
        UniqueConstraint(
            "chat_id",
            "message_thread_id",
            name="uq_user_topics_chat_id_message_thread_id",
        ),
        CheckConstraint(_NAME_CHECK, name="name"),
        CheckConstraint(_ICON_COLOR_CHECK, name="icon_color"),
        CheckConstraint(
            "icon_custom_emoji_id IS NULL OR icon_custom_emoji_id ~ '^[0-9]{1,32}$'",
            name="icon_custom_emoji_id_format",
        ),
        CheckConstraint("message_thread_id > 0", name="message_thread_id_positive"),
        Index("ix_user_topics_user_id", "user_id"),
        Index("ix_user_topics_telegram_profile_id", "telegram_profile_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    telegram_profile_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("telegram_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(16), nullable=False)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    message_thread_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    icon_color: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    icon_custom_emoji_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
