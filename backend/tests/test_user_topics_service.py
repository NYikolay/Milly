from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from backend.application.ports.topics import TopicRepository
from backend.application.topics.service import TopicService
from backend.core.errors import ConflictError, ErrorCode, UnauthorizedError
from backend.domain.entities import UserTopic
from backend.domain.enums import TopicIconColor, TopicName

NOW = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)
USER_ID = 7
PROFILE_ID = 11


def clock() -> datetime:
    """Return the fixed service clock."""
    return NOW


def make_repository() -> AsyncMock:
    """Build an async repository double constrained to the topic port."""
    return AsyncMock(spec=TopicRepository)


def make_service(repository: AsyncMock) -> TopicService:
    """Build a topic service with the fixed clock."""
    return TopicService(repository, clock=clock)


def make_topic(**overrides: object) -> UserTopic:
    """Build a domain topic with deterministic values."""
    values: dict[str, object] = {
        "id": 1,
        "user_id": USER_ID,
        "telegram_profile_id": PROFILE_ID,
        "name": "reminder",
        "chat_id": -1001234567890,
        "message_thread_id": 42,
        "icon_color": 7322096,
        "icon_custom_emoji_id": None,
        "created_at": NOW,
        "updated_at": NOW,
    }
    values.update(overrides)
    return UserTopic(**values)  # type: ignore[arg-type]


async def _return_topic(topic: UserTopic) -> UserTopic:
    """Return the topic passed to the repository double."""
    return topic


async def test_list_delegates_to_repository() -> None:
    """Topic listing delegates to the repository for the current user."""
    repository = make_repository()
    topics = [make_topic(id=1), make_topic(id=2, name="tasks")]
    repository.list_topics.return_value = topics

    result = await make_service(repository).list(USER_ID)

    assert list(result) == topics
    repository.list_topics.assert_awaited_once_with(USER_ID)


async def test_create_resolves_profile_and_persists_topic() -> None:
    """Create resolves the profile, checks the name, and stores the topic."""
    repository = make_repository()
    repository.get_telegram_profile_id.return_value = PROFILE_ID
    repository.get_topic_by_name.return_value = None
    repository.add_topic.side_effect = _return_topic

    topic = await make_service(repository).create(
        USER_ID,
        name=TopicName.REMINDER,
        chat_id=-1001234567890,
        message_thread_id=42,
        icon_color=TopicIconColor.BLUE,
        icon_custom_emoji_id="5368324170671202286",
    )

    assert topic.user_id == USER_ID
    assert topic.telegram_profile_id == PROFILE_ID
    assert topic.name == "reminder"
    assert topic.chat_id == -1001234567890
    assert topic.message_thread_id == 42
    assert topic.icon_color == 7322096
    assert topic.icon_custom_emoji_id == "5368324170671202286"
    assert topic.created_at == NOW
    assert topic.updated_at == NOW
    repository.get_telegram_profile_id.assert_awaited_once_with(USER_ID)
    repository.get_topic_by_name.assert_awaited_once_with(USER_ID, "reminder")
    repository.add_topic.assert_awaited_once()


async def test_create_without_profile_raises_unauthorized() -> None:
    """Reject topic registration when the user has no Telegram profile."""
    repository = make_repository()
    repository.get_telegram_profile_id.return_value = None

    with pytest.raises(UnauthorizedError) as error:
        await make_service(repository).create(
            USER_ID,
            name=TopicName.TASKS,
            chat_id=-1001234567890,
            message_thread_id=42,
            icon_color=None,
            icon_custom_emoji_id=None,
        )

    assert error.value.code is ErrorCode.UNAUTHORIZED
    repository.add_topic.assert_not_awaited()


async def test_create_duplicate_name_raises_conflict() -> None:
    """Reject a second topic with the same name for one user."""
    repository = make_repository()
    repository.get_telegram_profile_id.return_value = PROFILE_ID
    repository.get_topic_by_name.return_value = make_topic()

    with pytest.raises(ConflictError) as error:
        await make_service(repository).create(
            USER_ID,
            name=TopicName.REMINDER,
            chat_id=-1001234567890,
            message_thread_id=42,
            icon_color=None,
            icon_custom_emoji_id=None,
        )

    assert error.value.code is ErrorCode.CONFLICT
    repository.add_topic.assert_not_awaited()


async def test_create_keeps_optional_icons_empty() -> None:
    """Store null icon fields when the bot omits them."""
    repository = make_repository()
    repository.get_telegram_profile_id.return_value = PROFILE_ID
    repository.get_topic_by_name.return_value = None
    repository.add_topic.side_effect = _return_topic

    topic = await make_service(repository).create(
        USER_ID,
        name=TopicName.FINANCE,
        chat_id=-1001234567890,
        message_thread_id=43,
        icon_color=None,
        icon_custom_emoji_id=None,
    )

    assert topic.icon_color is None
    assert topic.icon_custom_emoji_id is None
