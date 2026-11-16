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
