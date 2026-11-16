# User Topics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `user_topics` table and create/list endpoints so an external Telegram bot can register forum topics for a user.

**Architecture:** New `UserTopic` domain entity with `TopicName`/`TopicIconColor` enums, a `TopicRepository` port with a SQLAlchemy adapter, a `TopicService` in the application layer, a composition factory, and `POST/GET /api/v1/topics` routes using the existing `CurrentAccessDep`. The bot creates the Telegram topic; backend only stores and returns metadata.

**Tech Stack:** Python 3.14, FastAPI 0.156.x, Pydantic 2.x, SQLAlchemy 2.x async, Alembic, PostgreSQL, pytest.

**Spec:** `docs/superpowers/specs/2026-11-15-user-topics-design.md`

## Global Constraints

- Do not add runtime or dev dependencies.
- `domain` and `application` must not import FastAPI, Starlette, SQLAlchemy, Pydantic, ORM models, infrastructure, composition, or task modules.
- `api` must not import ORM models or concrete infrastructure; use composition through `api/deps.py`.
- All API errors use `ErrorCode`/`AppError`; never raise string-coded HTTP errors for business failures.
- New routes use `StandardizedAPIRouter` and `document_errors`.
- Every new function, method, and class needs an English docstring with `Purpose`, plus `Args`/`Returns`/`Raises`/`Notes` where applicable.
- Services and repositories flush but never commit; `SessionDep` owns the transaction boundary.
- Exact topic names: `reminder`, `finance`, `support`, `tasks`, `workspaces`.
- Exact icon colors: `7322096`, `16766590`, `13338331`, `9367192`, `16749490`, `16478047`.
- `chat_id` is a signed 64-bit integer; group/supergroup IDs may be negative.
- `message_thread_id` is a positive 64-bit integer.
- `telegram_profile_id` is always derived server-side from the authenticated `user_id`; never accepted from the request.
- No update/delete endpoints in this iteration.
- Final verification: `poetry run pytest -q`, `poetry run ruff check .`, `poetry run ruff format --check src tests`, `poetry run mypy src tests`, `graphify update .`.

## Review Focus

- Registering the same `(user_id, name)` twice returns `409`, never a duplicate row.
- A negative `chat_id` is accepted, while `message_thread_id = 0` or negative returns `422`.
- An invalid `name`, `icon_color`, or non-digit `icon_custom_emoji_id` returns `422` before any repository write.
- Listing returns only the authenticated user's topics and never another user's rows.
- A user without a Telegram profile gets `401` on create, not a server error.
- The same `(chat_id, message_thread_id)` cannot be registered twice.
- Both JWT and bot-HMAC authentication reach the routes; missing credentials get `401`.

---

### Task 1: Domain schema, ORM model, and migration

**Files:**
- Modify: `src/backend/domain/enums.py`
- Modify: `src/backend/domain/entities.py`
- Create: `src/backend/models/user_topic.py`
- Modify: `src/backend/models/__init__.py`
- Create: `alembic/versions/0008_user_topics.py`
- Modify: `tests/test_domain_entities.py`
- Create: `tests/test_user_topics_models.py`
- Create: `tests/test_user_topics_migration.py`

**Interfaces:**
- Consumes: `backend.db.base.Base`, the project naming convention, existing `users` and `telegram_profiles` tables.
- Produces:
  - `TopicName(StrEnum)` with `REMINDER`, `FINANCE`, `SUPPORT`, `TASKS`, `WORKSPACES`.
  - `TopicIconColor(IntEnum)` with the six exact colors.
  - `UserTopic` domain dataclass.
  - `backend.models.user_topic.UserTopic` ORM model with `__tablename__ = "user_topics"`.
  - Alembic revision `0008_user_topics` revising `0007_lazy_recurring_tasks`.

- [ ] **Step 1: Write the failing domain and model tests**

Add this import and tuple entry to `tests/test_domain_entities.py`:

```python
from backend.domain.entities import UserTopic
from backend.models.user_topic import UserTopic as UserTopicRow
```

Add `(UserTopic, UserTopicRow),` to the `parametrize` list in `test_domain_entity_has_every_orm_column`.

Create `tests/test_user_topics_models.py`:

```python
from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKeyConstraint,
    Identity,
    String,
    UniqueConstraint,
)

import backend.models  # noqa: F401
from backend.db.base import Base


def test_user_topics_table_is_registered() -> None:
    """Register the user_topics table in ORM metadata."""
    assert "user_topics" in Base.metadata.tables


def test_user_topics_columns() -> None:
    """Expose the persisted topic columns and nullability."""
    table = Base.metadata.tables["user_topics"]
    assert isinstance(table.c.id.type, BigInteger)
    assert isinstance(table.c.id.identity, Identity)
    for name in (
        "user_id",
        "telegram_profile_id",
        "chat_id",
        "message_thread_id",
        "icon_color",
    ):
        assert isinstance(table.c[name].type, BigInteger)
    assert isinstance(table.c.name.type, String)
    assert table.c.name.type.length == 16
    assert isinstance(table.c.icon_custom_emoji_id.type, String)
    assert table.c.icon_custom_emoji_id.type.length == 32
    assert table.c.icon_color.nullable is True
    assert table.c.icon_custom_emoji_id.nullable is True
    for name in ("user_id", "telegram_profile_id", "name", "chat_id", "message_thread_id"):
        assert table.c[name].nullable is False


def test_user_topics_foreign_keys_cascade() -> None:
    """Cascade topics with their user and Telegram profile."""
    table = Base.metadata.tables["user_topics"]
    targets = {
        constraint.elements[0].target_fullname: constraint
        for constraint in table.foreign_key_constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }
    assert set(targets) == {"users.id", "telegram_profiles.id"}
    assert all(constraint.ondelete == "CASCADE" for constraint in targets.values())


def test_user_topics_unique_constraints() -> None:
    """Allow one topic per name per user and one registration per Telegram thread."""
    table = Base.metadata.tables["user_topics"]
    unique_columns = {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("user_id", "name") in unique_columns
    assert ("chat_id", "message_thread_id") in unique_columns


def test_user_topics_check_constraints() -> None:
    """Pin the allowed names, icon colors, and positive thread identifier."""
    table = Base.metadata.tables["user_topics"]
    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert set(checks) == {
        "ck_user_topics_name",
        "ck_user_topics_icon_color",
        "ck_user_topics_icon_custom_emoji_id_format",
        "ck_user_topics_message_thread_id_positive",
    }
    assert "'reminder', 'finance', 'support', 'tasks', 'workspaces'" in checks[
        "ck_user_topics_name"
    ]
    for color in (
        "7322096",
        "16766590",
        "13338331",
        "9367192",
        "16749490",
        "16478047",
    ):
        assert color in checks["ck_user_topics_icon_color"]
    assert "icon_custom_emoji_id ~ '^[0-9]{1,32}$'" in checks[
        "ck_user_topics_icon_custom_emoji_id_format"
    ]
    assert checks["ck_user_topics_message_thread_id_positive"] == "message_thread_id > 0"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_domain_entities.py tests/test_user_topics_models.py -q`

Expected: FAIL with `ImportError` / missing `user_topics` table.

- [ ] **Step 3: Implement the enums and domain entity**

In `src/backend/domain/enums.py`, append:

```python
class TopicName(StrEnum):
    """Fixed Telegram forum topic names for a user."""

    REMINDER = "reminder"
    FINANCE = "finance"
    SUPPORT = "support"
    TASKS = "tasks"
    WORKSPACES = "workspaces"


class TopicIconColor(IntEnum):
    """Allowed Telegram forum topic icon colors from the Bot API."""

    BLUE = 7322096
    YELLOW = 16766590
    PURPLE = 13338331
    GREEN = 9367192
    PINK = 16749490
    RED = 16478047
```

Change the import at the top from `from enum import StrEnum` to `from enum import IntEnum, StrEnum`.

In `src/backend/domain/entities.py`, append:

```python
@dataclass
class UserTopic:
    """Telegram forum topic registered for an application user."""

    user_id: int
    telegram_profile_id: int
    name: str
    chat_id: int
    message_thread_id: int
    id: int = 0
    icon_color: int | None = None
    icon_custom_emoji_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
```

- [ ] **Step 4: Implement the ORM model and exports**

Create `src/backend/models/user_topic.py`:

```python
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
    "icon_color IS NULL OR icon_color IN "
    f"({', '.join(str(item.value) for item in TopicIconColor)})"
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
```

Update `src/backend/models/__init__.py` to import and export `UserTopic`.

- [ ] **Step 5: Run the model tests to verify they pass**

Run: `poetry run pytest tests/test_domain_entities.py tests/test_user_topics_models.py -q`

Expected: PASS.

- [ ] **Step 6: Write the failing migration test**

Create `tests/test_user_topics_migration.py`:

```python
from __future__ import annotations

import importlib.util
import io
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations

from backend.db.base import Base

MIGRATION_PATH = Path("alembic/versions/0008_user_topics.py")


def _load_migration() -> ModuleType:
    """Load the user-topics migration module from disk."""
    spec = importlib.util.spec_from_file_location("migration_0008", MIGRATION_PATH)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _render_sql(
    migration: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    run: Callable[[], None],
) -> str:
    """Render one migration step offline and return its SQL text."""
    output = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql",
        opts={
            "target_metadata": Base.metadata,
            "as_sql": True,
            "output_buffer": output,
        },
    )
    monkeypatch.setattr(migration, "op", Operations(context))
    run()
    return output.getvalue()


def test_user_topics_migration_chain() -> None:
    """Chain the user-topics migration after lazy recurring tasks."""
    migration = _load_migration()
    assert migration.revision == "0008_user_topics"
    assert migration.down_revision == "0007_lazy_recurring_tasks"


def test_user_topics_migration_upgrade_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Create the table and indexes on upgrade and remove them on downgrade."""
    migration = _load_migration()

    upgrade_sql = _render_sql(migration, monkeypatch, migration.upgrade)
    assert "CREATE TABLE user_topics" in upgrade_sql
    assert "CONSTRAINT ck_user_topics_name CHECK" in upgrade_sql
    assert "CONSTRAINT ck_user_topics_icon_color CHECK" in upgrade_sql
    assert "CONSTRAINT ck_user_topics_icon_custom_emoji_id_format CHECK" in upgrade_sql
    assert "CREATE INDEX ix_user_topics_user_id" in upgrade_sql
    assert "CREATE INDEX ix_user_topics_telegram_profile_id" in upgrade_sql
    assert "7322096" in upgrade_sql
    assert "workspaces" in upgrade_sql

    downgrade_sql = _render_sql(migration, monkeypatch, migration.downgrade)
    assert "DROP TABLE user_topics" in downgrade_sql
```

- [ ] **Step 7: Run the migration test to verify it fails**

Run: `poetry run pytest tests/test_user_topics_migration.py -q`

Expected: FAIL because `0008_user_topics.py` does not exist.

- [ ] **Step 8: Implement the migration**

Create `alembic/versions/0008_user_topics.py`:

```python
"""user topics

Revision ID: 0008_user_topics
Revises: 0007_lazy_recurring_tasks
Create Date: 2026-11-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0008_user_topics"
down_revision: str | None = "0007_lazy_recurring_tasks"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """
    Create the user-topics table.

    Purpose:
        Persist Telegram forum topics registered by an external bot for a
        user and their Telegram profile.

    Notes:
        - ``chat_id`` is signed because supergroup identifiers are negative.
        - ``message_thread_id`` is positive and unique per chat.
        - The name and icon-color checks mirror the Bot API constraints.
    """
    op.create_table(
        "user_topics",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("telegram_profile_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=16), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_thread_id", sa.BigInteger(), nullable=False),
        sa.Column("icon_color", sa.BigInteger(), nullable=True),
        sa.Column("icon_custom_emoji_id", sa.String(length=32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "name IN ('reminder', 'finance', 'support', 'tasks', 'workspaces')",
            name="name",
        ),
        sa.CheckConstraint(
            "icon_color IS NULL OR icon_color IN "
            "(7322096, 16766590, 13338331, 9367192, 16749490, 16478047)",
            name="icon_color",
        ),
        sa.CheckConstraint(
            "icon_custom_emoji_id IS NULL OR icon_custom_emoji_id ~ '^[0-9]{1,32}$'",
            name="icon_custom_emoji_id_format",
        ),
        sa.CheckConstraint("message_thread_id > 0", name="message_thread_id_positive"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_topics_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["telegram_profile_id"],
            ["telegram_profiles.id"],
            name="fk_user_topics_telegram_profile_id_telegram_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_topics"),
        sa.UniqueConstraint("user_id", "name", name="uq_user_topics_user_id_name"),
        sa.UniqueConstraint(
            "chat_id",
            "message_thread_id",
            name="uq_user_topics_chat_id_message_thread_id",
        ),
    )
    op.create_index("ix_user_topics_user_id", "user_topics", ["user_id"])
    op.create_index(
        "ix_user_topics_telegram_profile_id",
        "user_topics",
        ["telegram_profile_id"],
    )


def downgrade() -> None:
    """
    Drop the user-topics table.

    Purpose:
        Revert the schema to the lazy-recurring-tasks revision.

    Notes:
        - Destructive: all registered topics are lost.
    """
    op.drop_index("ix_user_topics_telegram_profile_id", table_name="user_topics")
    op.drop_index("ix_user_topics_user_id", table_name="user_topics")
    op.drop_table("user_topics")
```

- [ ] **Step 9: Run the schema tests to verify they pass**

Run: `poetry run pytest tests/test_domain_entities.py tests/test_user_topics_models.py tests/test_user_topics_migration.py -q`

Expected: PASS.

- [ ] **Step 10: Commit**

```bash
git add src/backend/domain/enums.py src/backend/domain/entities.py \
  src/backend/models/user_topic.py src/backend/models/__init__.py \
  alembic/versions/0008_user_topics.py \
  tests/test_domain_entities.py tests/test_user_topics_models.py \
  tests/test_user_topics_migration.py
git commit -m "feat: add user topics schema"
```

---

### Task 2: Persistence port, mapper, and SQLAlchemy repository

**Files:**
- Create: `src/backend/application/ports/topics.py`
- Create: `src/backend/infrastructure/persistence/sqlalchemy/topic_repository.py`
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/mappers.py`
- Create: `tests/test_user_topics_repository.py`

**Interfaces:**
- Consumes: `UserTopic` entity, ORM `UserTopic` model, `topic_to_entity` created here.
- Produces:
  - `TopicRepository` protocol with `get_telegram_profile_id`, `get_topic_by_name`, `list_topics`, `add_topic`.
  - `SqlAlchemyTopicRepository(session: AsyncSession)`.
  - `topic_to_entity(row: UserTopicRow) -> UserTopic`.

- [ ] **Step 1: Write the failing repository tests**

Create `tests/test_user_topics_repository.py`:

```python
from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from sqlalchemy.dialects import postgresql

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


class _Session:
    """Async session double that records statements and assigned identifiers."""

    def __init__(self, *results: _Result) -> None:
        """Store the results returned by successive execute calls."""
        self.results = list(results)
        self.statements: list[Any] = []
        self.added: list[Any] = []
        self.flush_count = 0
        self._next_id = 1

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
        """Record a flush."""
        self.flush_count += 1


def _compile(statement: Any) -> str:
    """Compile a recorded statement with literal binds."""
    return str(
        statement.compile(
            dialect=postgresql.dialect(),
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
    topic = UserTopic(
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

    result = await repository.add_topic(topic)

    assert result.id == 1
    assert result.name == "tasks"
    assert session.flush_count == 1
    assert session.added[0].user_id == USER_ID
    assert session.added[0].telegram_profile_id == PROFILE_ID
    assert session.added[0].chat_id == -1001234567890
```

- [ ] **Step 2: Run the repository tests to verify they fail**

Run: `poetry run pytest tests/test_user_topics_repository.py -q`

Expected: FAIL with missing repository module.

- [ ] **Step 3: Implement the port, mapper, and repository**

Create `src/backend/application/ports/topics.py`:

```python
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

        Notes:
            - Flushes but does not commit.
        """
        ...
```

Add to `src/backend/infrastructure/persistence/sqlalchemy/mappers.py`:

```python
def topic_to_entity(row: UserTopicRow) -> UserTopicEntity:
    """
    Map an ORM user-topic row to a domain topic.

    Purpose:
        Convert a persistence row into the ORM-free entity consumed by the
        topic service and API mapper.

    Args:
        row: SQLAlchemy ``UserTopic`` row.

    Returns:
        UserTopicEntity: Domain topic populated from persisted columns.
    """
    return UserTopicEntity(
        id=row.id,
        user_id=row.user_id,
        telegram_profile_id=row.telegram_profile_id,
        name=row.name,
        chat_id=row.chat_id,
        message_thread_id=row.message_thread_id,
        icon_color=row.icon_color,
        icon_custom_emoji_id=row.icon_custom_emoji_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
```

Create `src/backend/infrastructure/persistence/sqlalchemy/topic_repository.py`:

```python
"""SQLAlchemy implementation of the user-topic persistence port."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.entities import UserTopic
from backend.infrastructure.persistence.sqlalchemy.mappers import topic_to_entity
from backend.models.telegram_profile import TelegramProfile as TelegramProfileRow
from backend.models.user_topic import UserTopic as UserTopicRow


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
        """Load the Telegram profile identifier for a user."""
        result = await self._session.execute(
            select(TelegramProfileRow.id).where(
                TelegramProfileRow.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_topic_by_name(self, user_id: int, name: str) -> UserTopic | None:
        """Load one owned topic by its fixed name."""
        result = await self._session.execute(
            select(UserTopicRow).where(
                UserTopicRow.user_id == user_id,
                UserTopicRow.name == name,
            )
        )
        row = result.scalar_one_or_none()
        return topic_to_entity(row) if row is not None else None

    async def list_topics(self, user_id: int) -> Sequence[UserTopic]:
        """List owned topics ordered by name and identifier."""
        result = await self._session.execute(
            select(UserTopicRow)
            .where(UserTopicRow.user_id == user_id)
            .order_by(UserTopicRow.name, UserTopicRow.id)
        )
        return [topic_to_entity(row) for row in result.scalars().all()]

    async def add_topic(self, topic: UserTopic) -> UserTopic:
        """Insert a fresh topic row and return the flushed entity."""
        row = _new_topic_row(topic)
        self._session.add(row)
        await self._session.flush()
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
```

The short repository docstrings above are placeholders. Expand each public method docstring to the project template (`Purpose`, `Args`, `Returns`, `Notes`) using the matching protocol docstrings in `src/backend/application/ports/topics.py` as the source; AGENTS.md requires maintained docstrings.

- [ ] **Step 4: Run the repository tests to verify they pass**

Run: `poetry run pytest tests/test_user_topics_repository.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/ports/topics.py \
  src/backend/infrastructure/persistence/sqlalchemy/topic_repository.py \
  src/backend/infrastructure/persistence/sqlalchemy/mappers.py \
  tests/test_user_topics_repository.py
git commit -m "feat: add user topic persistence adapter"
```

---

### Task 3: Topic service and composition factory

**Files:**
- Create: `src/backend/application/topics/__init__.py`
- Create: `src/backend/application/topics/service.py`
- Create: `src/backend/composition/topics.py`
- Create: `tests/test_user_topics_service.py`
- Modify: `tests/test_composition.py`

**Interfaces:**
- Consumes: `TopicRepository`, `UserTopic`, `TopicName`, `TopicIconColor`.
- Produces:
  - `TopicService.list(user_id: int) -> Sequence[UserTopic]`.
  - `TopicService.create(user_id: int, *, name: TopicName, chat_id: int, message_thread_id: int, icon_color: TopicIconColor | None, icon_custom_emoji_id: str | None) -> UserTopic`.
  - `build_topic_service(session: AsyncSession, *, clock: Clock | None = None) -> TopicService`.

- [ ] **Step 1: Write the failing service tests**

Create `tests/test_user_topics_service.py`:

```python
from __future__ import annotations

from collections.abc import Callable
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
```

- [ ] **Step 2: Run the service tests to verify they fail**

Run: `poetry run pytest tests/test_user_topics_service.py -q`

Expected: FAIL with missing service module.

- [ ] **Step 3: Implement the service**

Create `src/backend/application/topics/__init__.py` with a module docstring:

```python
"""Application services for user Telegram forum topics."""
```

Create `src/backend/application/topics/service.py`:

```python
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
            ConflictError: If the user already registered this topic name.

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
```

- [ ] **Step 4: Run the service tests to verify they pass**

Run: `poetry run pytest tests/test_user_topics_service.py -q`

Expected: PASS.

- [ ] **Step 5: Implement the composition factory and its test**

Create `src/backend/composition/topics.py`:

```python
"""Composition factory for user-topic application services."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.topics.service import TopicService
from backend.infrastructure.persistence.sqlalchemy.topic_repository import (
    SqlAlchemyTopicRepository,
)

Clock = Callable[[], datetime]


def build_topic_service(
    session: AsyncSession,
    *,
    clock: Clock | None = None,
) -> TopicService:
    """
    Build the topic service for one request session.

    Purpose:
        Select the SQLAlchemy topic adapter and bind the service to the
        caller's transaction.

    Args:
        session: Request-scoped async session owning the transaction.
        clock: Current-time provider. Defaults to the service UTC clock.

    Returns:
        TopicService: Topic service wired over the supplied session.

    Notes:
        - Constructing the adapter performs no I/O and opens no transaction.
        - The service does not commit; the request dependency owns the
          transaction boundary.
    """
    return TopicService(SqlAlchemyTopicRepository(session), clock=clock)
```

Add to `tests/test_composition.py`:

```python
from backend.application.topics.service import TopicService
from backend.composition.topics import build_topic_service


def test_topic_composition_builds_service() -> None:
    """Build the topic service over the supplied session."""
    service = build_topic_service(RecordingSession())  # type: ignore[arg-type]
    assert isinstance(service, TopicService)
```

- [ ] **Step 6: Run the service and composition tests to verify they pass**

Run: `poetry run pytest tests/test_user_topics_service.py tests/test_composition.py -q`

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/backend/application/topics \
  src/backend/composition/topics.py \
  tests/test_user_topics_service.py tests/test_composition.py
git commit -m "feat: add user topic service"
```

---

### Task 4: API endpoints, OpenAPI contract, and docs

**Files:**
- Create: `src/backend/api/topic_schemas.py`
- Create: `src/backend/api/mappers/topics.py`
- Create: `src/backend/api/routes/topics.py`
- Modify: `src/backend/api/deps.py`
- Modify: `src/backend/api/router.py`
- Create: `tests/test_topics_api.py`
- Modify: `tests/test_api_mappers.py`
- Modify: `tests/test_openapi_contract.py`
- Modify: `docs/api.md`

**Interfaces:**
- Consumes: `TopicService`, `UserTopic`, `TopicName`, `TopicIconColor`, `CurrentAccessDep`.
- Produces:
  - `TopicCreate`, `TopicResponse`, `TopicListResponse`.
  - `topic_response(topic: UserTopic) -> TopicResponse`.
  - `GET /api/v1/topics` with operation ID `topics-list_topics`.
  - `POST /api/v1/topics` with operation ID `topics-create_topic`.
  - `TopicServiceDep`.

- [ ] **Step 1: Write the failing API tests**

Create `tests/test_topics_api.py`:

```python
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
```

- [ ] **Step 2: Add the failing mapper test and update the OpenAPI contract expectations**

Add to `tests/test_api_mappers.py`:

```python
from backend.api.mappers.topics import topic_response
from backend.domain.entities import UserTopic
from backend.domain.enums import TopicIconColor, TopicName


def test_topic_response_maps_enum_and_timestamp_fields() -> None:
    """Map a domain topic to the public response with enum values."""
    topic = UserTopic(
        id=1,
        user_id=7,
        telegram_profile_id=11,
        name="reminder",
        chat_id=-1001234567890,
        message_thread_id=42,
        icon_color=7322096,
        icon_custom_emoji_id="5368324170671202286",
        created_at=NOW,
        updated_at=NOW,
    )

    response = topic_response(topic)

    assert response.id == 1
    assert response.name is TopicName.REMINDER
    assert response.chat_id == -1001234567890
    assert response.message_thread_id == 42
    assert response.icon_color is TopicIconColor.BLUE
    assert response.icon_custom_emoji_id == "5368324170671202286"
    assert response.created_at == NOW
```

Update `tests/test_openapi_contract.py`:

- Add `"/api/v1/topics",` to `EXPECTED_PATHS`.
- Add to `EXPECTED_OPERATION_IDS`:
  ```python
  "get /api/v1/topics": "topics-list_topics",
  "post /api/v1/topics": "topics-create_topic",
  ```
- Add to `EXPECTED_ERROR_STATUSES`:
  ```python
  "get /api/v1/topics": _AUTH_ERROR_STATUSES,
  "post /api/v1/topics": _CONFLICT_ERROR_STATUSES,
  ```
- Add to `EXPECTED_SUCCESS_SCHEMAS`:
  ```python
  "get /api/v1/topics": {"200": "TopicListResponse"},
  "post /api/v1/topics": {"201": "TopicResponse"},
  ```

- [ ] **Step 3: Run the API, mapper, and contract tests to verify they fail**

Run: `poetry run pytest tests/test_topics_api.py tests/test_api_mappers.py tests/test_openapi_contract.py -q`

Expected: FAIL with missing route/schemas.

- [ ] **Step 4: Implement the API schemas and mapper**

Create `src/backend/api/topic_schemas.py`:

```python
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
        pattern=r"^\d+$",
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
```

Create `src/backend/api/mappers/topics.py`:

```python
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
        icon_color=(
            TopicIconColor(topic.icon_color) if topic.icon_color is not None else None
        ),
        icon_custom_emoji_id=topic.icon_custom_emoji_id,
        created_at=topic.created_at,
        updated_at=topic.updated_at,
    )
```

- [ ] **Step 5: Implement the dependency and routes**

Add to `src/backend/api/deps.py`:

```python
from backend.application.topics.service import TopicService
from backend.composition.topics import build_topic_service


async def get_topic_service(session: SessionDep) -> TopicService:
    """
    Build the topic service for the current request.

    Purpose:
        Keep topic routes on the same request-scoped session and transaction
        boundary as the other protected routes.

    Args:
        session: Request-scoped database session.

    Returns:
        TopicService: Topic service backed by the request session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return build_topic_service(session)


TopicServiceDep = Annotated[TopicService, Depends(get_topic_service)]
```

Create `src/backend/api/routes/topics.py`:

```python
from __future__ import annotations

from fastapi import status

from backend.api.deps import CurrentAccessDep, TopicServiceDep
from backend.api.errors.openapi import StandardizedAPIRouter, document_errors
from backend.api.mappers.topics import topic_response
from backend.api.topic_schemas import TopicCreate, TopicListResponse, TopicResponse
from backend.core.errors import ErrorCode

router = StandardizedAPIRouter(prefix="/topics", tags=["topics"])

_LIST_ERRORS = {
    ErrorCode.UNAUTHORIZED: (
        "The bearer token or bot signature is missing or invalid, "
        "or the user has no Telegram profile."
    ),
}
_CREATE_ERRORS = {
    **_LIST_ERRORS,
    ErrorCode.CONFLICT: "A topic with the requested name already exists for the user.",
}


@router.get(
    "",
    response_model=TopicListResponse,
    responses=document_errors(_LIST_ERRORS),
)
async def list_topics(
    claims: CurrentAccessDep,
    service: TopicServiceDep,
) -> TopicListResponse:
    """
    List the authenticated user's Telegram topics.

    Purpose:
        Return every topic registered for the user with its Telegram chat and
        thread identifiers.

    Args:
        claims: Verified request principal.
        service: Topic service listing owned topics.

    Returns:
        TopicListResponse: Topics in ``(name, id)`` order.

    Raises:
        UnauthorizedError (HTTP 401): If the request is not authenticated.

    Notes:
        - The list is bounded by the five fixed topic names; no pagination.
    """
    topics = await service.list(claims.user_id)
    return TopicListResponse(items=[topic_response(topic) for topic in topics])


@router.post(
    "",
    response_model=TopicResponse,
    status_code=status.HTTP_201_CREATED,
    responses=document_errors(_CREATE_ERRORS),
)
async def create_topic(
    payload: TopicCreate,
    claims: CurrentAccessDep,
    service: TopicServiceDep,
) -> TopicResponse:
    """
    Register a Telegram topic created by the external bot.

    Purpose:
        Persist the topic metadata for the authenticated user after validating
        the fixed name, chat identifier, thread identifier, and icon fields.

    Args:
        payload: Topic creation fields supplied by the bot.
        claims: Verified request principal.
        service: Topic service performing creation.

    Returns:
        TopicResponse: The created topic with its generated identifier.

    Raises:
        UnauthorizedError (HTTP 401): If the request is not authenticated or
            the user has no Telegram profile.
        ConflictError (HTTP 409): If the user already registered this topic
            name.

    Notes:
        - ``telegram_profile_id`` is derived from the authenticated user, never
          from the request body.
        - The request-scoped session commits after the response is built.
    """
    topic = await service.create(
        claims.user_id,
        name=payload.name,
        chat_id=payload.chat_id,
        message_thread_id=payload.message_thread_id,
        icon_color=payload.icon_color,
        icon_custom_emoji_id=payload.icon_custom_emoji_id,
    )
    return topic_response(topic)
```

Update `src/backend/api/router.py`:

```python
from backend.api.routes import auth, color_palette, labels, projects, task_series, tasks, topics
...
api_router.include_router(topics.router)
```

- [ ] **Step 6: Run the API, mapper, contract, auth-matrix, and error tests**

Run:

```bash
poetry run pytest tests/test_topics_api.py tests/test_api_mappers.py \
  tests/test_openapi_contract.py tests/test_route_auth_matrix.py \
  tests/test_openapi_errors.py -q
```

Expected: PASS.

- [ ] **Step 7: Update the API guide**

In `docs/api.md`:

- Add to the operation ID table:
  ```markdown
  | `topics-list_topics` | `GET /api/v1/topics` |
  | `topics-create_topic` | `POST /api/v1/topics` |
  ```
- Add a final section before the closing content:
  ```markdown
  ## 16. Топики пользователя

  Бот создаёт форумный топик в Telegram и регистрирует его в backend.
  Backend не вызывает `createForumTopic`.

  - `POST /api/v1/topics` — сохранить топик; тело содержит `name`
    (`reminder`, `finance`, `support`, `tasks`, `workspaces`), `chat_id`,
    `message_thread_id` и опциональные `icon_color` / `icon_custom_emoji_id`.
  - `GET /api/v1/topics` — вернуть топики текущего пользователя.
  - Повторный `name` для того же пользователя возвращает `409 conflict`.
  - `chat_id` может быть отрицательным для супергрупп; `message_thread_id`
    всегда больше нуля.
  - `telegram_profile_id` определяется сервером по текущему пользователю.
  ```

- [ ] **Step 8: Run the full verification suite**

Run:

```bash
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
graphify update .
```

Expected: all commands exit 0. If `graphify` is unavailable, report it in the task report instead of claiming it passed.

- [ ] **Step 9: Commit**

```bash
git add src/backend/api/topic_schemas.py \
  src/backend/api/mappers/topics.py \
  src/backend/api/routes/topics.py \
  src/backend/api/deps.py src/backend/api/router.py \
  tests/test_topics_api.py tests/test_api_mappers.py \
  tests/test_openapi_contract.py docs/api.md
git commit -m "feat: add user topics API"
```

---

## Self-Review

- Spec coverage: table, constraints, create/list endpoints, auth, validation, uniqueness, docs, and testing are each assigned to a task.
- Step scan: each step names a file, exact values, and a checkable command.
- Type consistency: `TopicName`, `TopicIconColor`, `UserTopic`, repository methods, service signatures, and API schemas use the same names across tasks.
- Review Focus tests: duplicate `409` and thread uniqueness are covered in model/service/API tests; negative `chat_id` and invalid fields in API tests; cross-user listing in API tests; missing profile in service/API tests; auth in API and route-matrix tests.
