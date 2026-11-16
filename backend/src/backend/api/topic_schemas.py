from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from backend.domain.enums import TopicIconColor, TopicName


class TopicCreate(BaseModel):
    """Fields accepted when registering a Telegram forum topic."""

    name: TopicName
    chat_id: int = Field(ge=-(2**63), le=2**63 - 1)
    message_thread_id: int = Field(gt=0, le=2**63 - 1)
    icon_color: TopicIconColor | None = None
    icon_custom_emoji_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=32,
        pattern=r"^[0-9]+$",
    )


class TopicResponse(BaseModel):
    """Registered Telegram forum topic exposed to clients."""

    id: int
    name: TopicName
    chat_id: int
    message_thread_id: int
    icon_color: TopicIconColor | None
    icon_custom_emoji_id: str | None
    created_at: datetime
    updated_at: datetime


class TopicListResponse(BaseModel):
    """Topics owned by the authenticated user."""

    items: list[TopicResponse]
