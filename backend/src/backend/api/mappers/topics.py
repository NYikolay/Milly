"""Mappers from user-topic domain entities to API response models."""

from __future__ import annotations

from backend.api.topic_schemas import TopicResponse
from backend.domain.entities import UserTopic
from backend.domain.enums import TopicIconColor, TopicName


def topic_response(topic: UserTopic) -> TopicResponse:
    """
    Map a domain topic to its API response.

    Purpose:
        Serialize the stored topic without exposing persistence details.

    Args:
        topic: Domain topic owned by the authenticated user.

    Returns:
        TopicResponse: Topic fields exposed to clients.

    Notes:
        - ``icon_color`` is converted back to the allowed enum for validation
          and consistent JSON serialization.
    """
    return TopicResponse(
        id=topic.id,
        name=TopicName(topic.name),
        chat_id=topic.chat_id,
        message_thread_id=topic.message_thread_id,
        icon_color=(TopicIconColor(topic.icon_color) if topic.icon_color is not None else None),
        icon_custom_emoji_id=topic.icon_custom_emoji_id,
        created_at=topic.created_at,
        updated_at=topic.updated_at,
    )
