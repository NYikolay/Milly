from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from backend.api.deps import get_current_access, get_topic_service
from backend.core.errors import ConflictError, UnauthorizedError
from backend.domain.auth.models import AccessTokenClaims
from backend.domain.entities import UserTopic
from backend.domain.enums import TopicIconColor, TopicName

NOW = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)
USER_ID = 7
NON_ASCII_DIGITS = "\u0661\u0662\u0663"


def _claims() -> AccessTokenClaims:
    """Build verified access claims for an authenticated user."""
    return AccessTokenClaims(
        user_id=USER_ID,
        session_id=77,
        telegram_id=123,
        jti="test-jti",
        issued_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )


def _topic(
    *,
    topic_id: int = 1,
    name: str = "reminder",
    user_id: int = USER_ID,
) -> UserTopic:
    """Build a domain topic with deterministic values."""
    return UserTopic(
        id=topic_id,
        user_id=user_id,
        telegram_profile_id=11,
        name=name,
        chat_id=-1001234567890,
        message_thread_id=42,
        icon_color=7322096,
        icon_custom_emoji_id=None,
        created_at=NOW,
        updated_at=NOW,
    )


class FakeTopicService:
    """Topic service double backed by in-memory topics."""

    def __init__(self) -> None:
        """Initialize empty topic state and prepared errors."""
        self.topics: list[UserTopic] = []
        self.created: list[dict[str, object]] = []
        self.user_calls: list[tuple[str, int]] = []
        self.create_error: Exception | None = None

    async def list(self, user_id: int) -> Sequence[UserTopic]:
        """Return the prepared topics owned by the user."""
        self.user_calls.append(("list", user_id))
        return [topic for topic in self.topics if topic.user_id == user_id]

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
        """Record creation arguments and store a new topic."""
        self.created.append(
            {
                "user_id": user_id,
                "name": name,
                "chat_id": chat_id,
                "message_thread_id": message_thread_id,
                "icon_color": icon_color,
                "icon_custom_emoji_id": icon_custom_emoji_id,
            }
        )
        if self.create_error is not None:
            raise self.create_error
        topic = UserTopic(
            id=len(self.topics) + 1,
            user_id=user_id,
            telegram_profile_id=11,
            name=name.value,
            chat_id=chat_id,
            message_thread_id=message_thread_id,
            icon_color=icon_color.value if icon_color is not None else None,
            icon_custom_emoji_id=icon_custom_emoji_id,
            created_at=NOW,
            updated_at=NOW,
        )
        self.topics.append(topic)
        return topic


@pytest.fixture
def fake_topic_service() -> FakeTopicService:
    """Build a topic service double with no prepared topics."""
    return FakeTopicService()


@pytest.fixture
async def topic_client(
    app: FastAPI,
    fake_topic_service: FakeTopicService,
) -> AsyncIterator[AsyncClient]:
    """Yield a client authenticated against the fake topic service."""
    app.dependency_overrides[get_topic_service] = lambda: fake_topic_service
    app.dependency_overrides[get_current_access] = lambda: _claims()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_list_topics_returns_user_topics(
    topic_client: AsyncClient,
    fake_topic_service: FakeTopicService,
) -> None:
    """Return only the authenticated user's topics."""
    fake_topic_service.topics = [
        _topic(topic_id=1),
        _topic(topic_id=2, name="finance"),
        _topic(topic_id=3, name="reminder", user_id=8),
    ]

    response = await topic_client.get("/api/v1/topics")

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["items"]] == [1, 2]
    assert body["items"][0]["name"] == "reminder"
    assert fake_topic_service.user_calls == [("list", USER_ID)]


async def test_create_topic_returns_created_topic(
    topic_client: AsyncClient,
    fake_topic_service: FakeTopicService,
) -> None:
    """Accept a negative chat id and return the stored topic."""
    response = await topic_client.post(
        "/api/v1/topics",
        json={
            "name": "reminder",
            "chat_id": -1001234567890,
            "message_thread_id": 42,
            "icon_color": 7322096,
            "icon_custom_emoji_id": "5368324170671202286",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["name"] == "reminder"
    assert body["chat_id"] == -1001234567890
    assert body["message_thread_id"] == 42
    assert body["icon_color"] == 7322096
    assert body["icon_custom_emoji_id"] == "5368324170671202286"
    assert fake_topic_service.created == [
        {
            "user_id": USER_ID,
            "name": TopicName.REMINDER,
            "chat_id": -1001234567890,
            "message_thread_id": 42,
            "icon_color": TopicIconColor.BLUE,
            "icon_custom_emoji_id": "5368324170671202286",
        }
    ]


async def test_create_topic_duplicate_returns_conflict(
    topic_client: AsyncClient,
    fake_topic_service: FakeTopicService,
) -> None:
    """Render a duplicate topic name as a 409 conflict envelope."""
    fake_topic_service.create_error = ConflictError("Topic already exists")

    response = await topic_client.post(
        "/api/v1/topics",
        json={
            "name": "reminder",
            "chat_id": -1001234567890,
            "message_thread_id": 42,
        },
    )

    assert response.status_code == 409
    body = response.json()
    assert body["error"] is True
    assert body["code"] == "conflict"
    assert body["message"] == "Topic already exists"
    assert body["request_id"] == response.headers["x-request-id"]
    assert "details" not in body


async def test_create_topic_without_profile_returns_unauthorized(
    topic_client: AsyncClient,
    fake_topic_service: FakeTopicService,
) -> None:
    """Render a missing Telegram profile as a 401 envelope."""
    fake_topic_service.create_error = UnauthorizedError("Authentication required")

    response = await topic_client.post(
        "/api/v1/topics",
        json={
            "name": "tasks",
            "chat_id": -1001234567890,
            "message_thread_id": 42,
        },
    )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        (
            {"name": "unknown", "chat_id": -100, "message_thread_id": 1},
            "body.name",
        ),
        (
            {"name": "reminder", "chat_id": -100, "message_thread_id": 0},
            "body.message_thread_id",
        ),
        (
            {
                "name": "reminder",
                "chat_id": -100,
                "message_thread_id": 1,
                "icon_color": 123,
            },
            "body.icon_color",
        ),
        (
            {
                "name": "reminder",
                "chat_id": -100,
                "message_thread_id": 1,
                "icon_custom_emoji_id": "abc",
            },
            "body.icon_custom_emoji_id",
        ),
        (
            {
                "name": "reminder",
                "chat_id": -100,
                "message_thread_id": 1,
                "icon_custom_emoji_id": NON_ASCII_DIGITS,
            },
            "body.icon_custom_emoji_id",
        ),
    ],
)
async def test_create_topic_validates_input(
    topic_client: AsyncClient,
    fake_topic_service: FakeTopicService,
    payload: dict[str, object],
    field: str,
) -> None:
    """Reject invalid topic fields with a normalized 422 envelope."""
    response = await topic_client.post("/api/v1/topics", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert any(item["field"] == field for item in body["details"]["fields"])
    assert fake_topic_service.created == []


async def test_topics_require_authentication(client: AsyncClient) -> None:
    """Require bearer or bot authentication on every topic route."""
    for method, path, payload in (
        ("get", "/api/v1/topics", None),
        (
            "post",
            "/api/v1/topics",
            {"name": "reminder", "chat_id": -100, "message_thread_id": 1},
        ),
    ):
        response = await client.request(method, path, json=payload)
        assert response.status_code == 401
        assert response.json()["code"] == "unauthorized"
        assert response.json()["request_id"] == response.headers["x-request-id"]
