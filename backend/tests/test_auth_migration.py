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


def _load_migration() -> ModuleType:
    """Load the Bot API version migration module from disk."""
    path = Path("alembic/versions/0006_telegram_bot_api_version.py")
    spec = importlib.util.spec_from_file_location("migration_0006", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_auth_migration_chain() -> None:
    """Chain the Bot API version migration after the periodic series migration."""
    migration = _load_migration()
    assert migration.revision == "0006_telegram_bot_api_version"
    assert migration.down_revision == "0005_periodic_task_series"


def _render_migration_sql(
    migration: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    run: Callable[[], None],
) -> list[str]:
    """Render one migration step offline and return the emitted SQL statements."""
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
    return [statement.strip() for statement in output.getvalue().split(";") if statement.strip()]


def test_auth_migration_renders_exact_sql(monkeypatch: pytest.MonkeyPatch) -> None:
    """Render the migration offline and pin its exact SQL statements."""
    migration = _load_migration()

    upgrade_statements = _render_migration_sql(migration, monkeypatch, migration.upgrade)
    assert upgrade_statements == [
        "ALTER TABLE telegram_profiles ADD COLUMN bot_api_version VARCHAR(16)"
    ]

    downgrade_statements = _render_migration_sql(migration, monkeypatch, migration.downgrade)
    assert downgrade_statements == ["ALTER TABLE telegram_profiles DROP COLUMN bot_api_version"]
