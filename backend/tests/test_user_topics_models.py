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
    assert (
        "'reminder', 'finance', 'support', 'tasks', 'workspaces'" in checks["ck_user_topics_name"]
    )
    for color in (
        "7322096",
        "16766590",
        "13338331",
        "9367192",
        "16749490",
        "16478047",
    ):
        assert color in checks["ck_user_topics_icon_color"]
    assert (
        "icon_custom_emoji_id ~ '^[0-9]{1,32}$'"
        in checks["ck_user_topics_icon_custom_emoji_id_format"]
    )
    assert checks["ck_user_topics_message_thread_id_positive"] == "message_thread_id > 0"
