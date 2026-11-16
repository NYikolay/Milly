from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import EmulatedDBAPIException, IntegrityError

from backend.core.errors import ConflictError
from backend.domain.entities import UserTopic
from backend.infrastructure.persistence.sqlalchemy.topic_repository import (
    SqlAlchemyTopicRepository,
)

NOW = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)
USER_ID = 7
PROFILE_ID = 11


class _Result:
    """Prepared result returned by the recording session."""

    def __init__(self, *, scalar: Any = None, values: tuple[Any, ...] = ()) -> None:
        """Store the scalar and iterable values returned by the result."""
        self._scalar = scalar
        self._values = list(values)

    def scalar_one_or_none(self) -> Any:
        """Return the prepared scalar."""
        return self._scalar

    def scalars(self) -> _Result:
        """Return this result as the scalar collection."""
        return self

    def all(self) -> list[Any]:
        """Return the prepared scalar values."""
        return list(self._values)


class _UniqueViolation(Exception):
    """DB-API-style unique violation that exposes a constraint name."""

    def __init__(self, constraint_name: str) -> None:
        """Store the violated constraint name."""
        super().__init__(constraint_name)
        self.constraint_name = constraint_name


class _NestedTransaction:
    """Async savepoint double that propagates exceptions to the caller."""

    def __init__(self, session: _Session) -> None:
        """Bind the savepoint double to its recording session."""
        self._session = session

    async def __aenter__(self) -> _NestedTransaction:
        """Enter the simulated savepoint and count the attempt."""
        self._session.nested_count += 1
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: Any,
    ) -> bool:
        """Propagate any exception raised inside the savepoint."""
        return False


class _Session:
    """Async session double that records statements and assigned identifiers."""

    def __init__(
        self,
        *results: _Result,
        flush_error: BaseException | None = None,
    ) -> None:
        """Store prepared results, the next flush error, and assigned identifiers."""
        self.results = list(results)
        self.statements: list[Any] = []
        self.added: list[Any] = []
        self.flush_count = 0
        self.nested_count = 0
        self._flush_error = flush_error
        self._next_id = 1

    def begin_nested(self) -> _NestedTransaction:
        """Open a simulated savepoint around the next insert."""
        return _NestedTransaction(self)

    async def execute(self, statement: Any) -> _Result:
        """Record and return the next prepared result."""
        self.statements.append(statement)
        return self.results.pop(0)

    def add(self, row: Any) -> None:
        """Record a row and simulate identity assignment on flush."""
        row.id = self._next_id
        self._next_id += 1
        self.added.append(row)

    async def flush(self) -> None:
        """Record a flush and raise the prepared integrity error, if any."""
        self.flush_count += 1
        if self._flush_error is not None:
            error = self._flush_error
            self._flush_error = None
            raise error


def _compile(statement: Any) -> str:
    """Compile a recorded statement with literal binds."""
    return str(
        statement.compile(
            dialect=cast(Any, postgresql.dialect)(),
            compile_kwargs={"literal_binds": True},
        )
    )


def _row(**overrides: Any) -> SimpleNamespace:
    """Build an ORM-like topic row for mapper assertions."""
    values: dict[str, Any] = {
        "id": 1,
        "user_id": USER_ID,
        "telegram_profile_id": PROFILE_ID,
        "name": "reminder",
        "chat_id": -1001234567890,
        "message_thread_id": 42,
        "icon_color": 7322096,
        "icon_custom_emoji_id": "5368324170671202286",
        "created_at": NOW,
        "updated_at": NOW,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _topic() -> UserTopic:
    """Build a domain topic with deterministic values."""
    return UserTopic(
        user_id=USER_ID,
        telegram_profile_id=PROFILE_ID,
        name="tasks",
        chat_id=-1001234567890,
        message_thread_id=43,
        icon_color=16766590,
        icon_custom_emoji_id=None,
        created_at=NOW,
        updated_at=NOW,
    )


def _integrity_error(constraint: str) -> IntegrityError:
    """Build the real asyncpg-shaped IntegrityError with a driver constraint name."""
    return IntegrityError(
        "INSERT INTO user_topics",
        {},
        EmulatedDBAPIException("duplicate key", _UniqueViolation(constraint)),
    )


async def test_get_telegram_profile_id_returns_owned_profile() -> None:
    """Resolve the profile identifier by user and no other column."""
    session = _Session(_Result(scalar=PROFILE_ID))
    repository = SqlAlchemyTopicRepository(session)  # type: ignore[arg-type]

    result = await repository.get_telegram_profile_id(USER_ID)

    assert result == PROFILE_ID
    sql = _compile(session.statements[0])
    assert "FROM telegram_profiles" in sql
    assert f"telegram_profiles.user_id = {USER_ID}" in sql


async def test_get_topic_by_name_returns_entity() -> None:
    """Map a matched topic row into the domain entity."""
    session = _Session(_Result(scalar=_row()))
    repository = SqlAlchemyTopicRepository(session)  # type: ignore[arg-type]

    result = await repository.get_topic_by_name(USER_ID, "reminder")

    assert result == UserTopic(
        id=1,
        user_id=USER_ID,
        telegram_profile_id=PROFILE_ID,
        name="reminder",
        chat_id=-1001234567890,
        message_thread_id=42,
        icon_color=7322096,
        icon_custom_emoji_id="5368324170671202286",
        created_at=NOW,
        updated_at=NOW,
    )
    sql = _compile(session.statements[0])
    assert f"user_topics.user_id = {USER_ID}" in sql
    assert "user_topics.name = 'reminder'" in sql


async def test_get_topic_by_name_returns_none() -> None:
    """Return None when no topic matches the user and name."""
    session = _Session(_Result(scalar=None))
    repository = SqlAlchemyTopicRepository(session)  # type: ignore[arg-type]

    assert await repository.get_topic_by_name(USER_ID, "reminder") is None


async def test_list_topics_filters_user_and_orders_by_name_id() -> None:
    """List only the user's topics in stable name/id order."""
    session = _Session(_Result(values=(_row(id=2), _row(id=1, name="finance"))))
    repository = SqlAlchemyTopicRepository(session)  # type: ignore[arg-type]

    result = await repository.list_topics(USER_ID)

    assert [topic.id for topic in result] == [2, 1]
    sql = _compile(session.statements[0])
    assert f"WHERE user_topics.user_id = {USER_ID}" in sql
    assert "ORDER BY user_topics.name, user_topics.id" in sql


async def test_add_topic_flushes_and_returns_generated_id() -> None:
    """Insert a fresh row, flush it, and return the generated identifier."""
    session = _Session()
    repository = SqlAlchemyTopicRepository(session)  # type: ignore[arg-type]

    result = await repository.add_topic(_topic())

    assert result.id == 1
    assert result.name == "tasks"
    assert session.nested_count == 1
    assert session.flush_count == 1
    assert session.added[0].user_id == USER_ID
    assert session.added[0].telegram_profile_id == PROFILE_ID
    assert session.added[0].chat_id == -1001234567890


async def test_add_topic_duplicate_name_raises_conflict() -> None:
    """Translate the user/name unique constraint into a topic conflict."""
    session = _Session(flush_error=_integrity_error("uq_user_topics_user_id_name"))
    repository = SqlAlchemyTopicRepository(session)  # type: ignore[arg-type]

    with pytest.raises(ConflictError, match="Topic already exists"):
        await repository.add_topic(_topic())

    assert session.nested_count == 1
    assert session.flush_count == 1


async def test_add_topic_duplicate_thread_raises_conflict() -> None:
    """Translate the chat/thread unique constraint into a conflict."""
    session = _Session(flush_error=_integrity_error("uq_user_topics_chat_id_message_thread_id"))
    repository = SqlAlchemyTopicRepository(session)  # type: ignore[arg-type]

    with pytest.raises(ConflictError, match="Telegram thread already registered"):
        await repository.add_topic(_topic())

    assert session.nested_count == 1
    assert session.flush_count == 1


async def test_add_topic_other_integrity_error_is_reraised() -> None:
    """Re-raise integrity errors that match no known unique constraint."""
    error = _integrity_error("uq_user_topics_unknown")
    session = _Session(flush_error=error)
    repository = SqlAlchemyTopicRepository(session)  # type: ignore[arg-type]

    with pytest.raises(IntegrityError) as raised:
        await repository.add_topic(_topic())

    assert raised.value is error
    assert session.nested_count == 1
    assert session.flush_count == 1
