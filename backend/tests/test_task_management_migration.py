from __future__ import annotations

import importlib.util
import io
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations

from backend.admin.views import ColorPaletteAdmin
from backend.db.base import Base
from backend.models.color_palette import ColorPalette


def _load_migration() -> ModuleType:
    """Load the task-management migration module from disk."""
    path = Path("alembic/versions/0003_task_management.py")
    spec = importlib.util.spec_from_file_location("migration_0003", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _load_generation_index_migration() -> ModuleType:
    """Load the series generation index migration module from disk."""
    path = Path("alembic/versions/0004_task_series_generation_idx.py")
    spec = importlib.util.spec_from_file_location("migration_0004", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _load_periodic_migration() -> ModuleType:
    """Load the periodic task-series migration module from disk."""
    path = Path("alembic/versions/0005_periodic_task_series.py")
    spec = importlib.util.spec_from_file_location("migration_0005", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _load_lazy_migration() -> ModuleType:
    """Load the lazy recurring-tasks migration module from disk."""
    path = Path("alembic/versions/0007_lazy_recurring_tasks.py")
    spec = importlib.util.spec_from_file_location("migration_0007", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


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


def test_periodic_migration_chain() -> None:
    """Chain the periodic migration after the series generation index."""
    migration = _load_periodic_migration()
    assert migration.revision == "0005_periodic_task_series"
    assert migration.down_revision == "0004_task_series_generation_idx"


def test_periodic_migration_upgrade_and_downgrade_operations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise the upgrade and downgrade branches through a recording operation fake."""
    migration = _load_periodic_migration()
    calls: list[tuple[object, ...]] = []

    class FakeOp:
        """Recording stand-in for the Alembic operations proxy."""

        def add_column(self, *args: object, **kwargs: object) -> None:
            """Record an add-column operation."""
            calls.append(("add_column", args, kwargs))

        def drop_constraint(self, *args: object, **kwargs: object) -> None:
            """Record a drop-constraint operation."""
            calls.append(("drop_constraint", args, kwargs))

        def create_check_constraint(self, *args: object, **kwargs: object) -> None:
            """Record a create-check-constraint operation."""
            calls.append(("create_check_constraint", args, kwargs))

        def drop_column(self, *args: object, **kwargs: object) -> None:
            """Record a drop-column operation."""
            calls.append(("drop_column", args, kwargs))

        def execute(self, *args: object, **kwargs: object) -> None:
            """Record an execute operation."""
            calls.append(("execute", args, kwargs))

    monkeypatch.setattr(migration, "op", FakeOp())
    migration.upgrade()
    assert any(call[0] == "add_column" for call in calls)
    assert any(call[0] == "create_check_constraint" for call in calls)
    calls.clear()
    migration.downgrade()
    assert any(call[0] == "drop_column" for call in calls)
    assert any(call[0] == "execute" for call in calls)


def test_periodic_migration_renders_exact_sql(monkeypatch: pytest.MonkeyPatch) -> None:
    """Render the periodic migration offline and pin its exact SQL statements."""
    migration = _load_periodic_migration()

    upgrade_statements = _render_migration_sql(migration, monkeypatch, migration.upgrade)
    assert upgrade_statements == [
        "ALTER TABLE task_series ADD COLUMN interval_days SMALLINT DEFAULT 1 NOT NULL",
        "ALTER TABLE task_series DROP CONSTRAINT ck_task_series_frequency_daily",
        "ALTER TABLE task_series DROP CONSTRAINT ck_task_series_frequency",
        (
            "ALTER TABLE task_series ADD CONSTRAINT ck_task_series_frequency"
            " CHECK (frequency IN ('daily', 'periodic'))"
        ),
        (
            "ALTER TABLE task_series ADD CONSTRAINT ck_task_series_interval_days_positive"
            " CHECK (interval_days >= 1)"
        ),
        (
            "ALTER TABLE task_series ADD CONSTRAINT ck_task_series_frequency_interval"
            " CHECK ((frequency = 'daily' AND interval_days = 1)"
            " OR (frequency = 'periodic' AND interval_days >= 2))"
        ),
    ]

    downgrade_statements = _render_migration_sql(migration, monkeypatch, migration.downgrade)
    assert downgrade_statements == [
        "UPDATE task_series SET frequency = 'daily', interval_days = 1"
        " WHERE frequency = 'periodic'",
        "ALTER TABLE task_series DROP CONSTRAINT ck_task_series_frequency_interval",
        "ALTER TABLE task_series DROP CONSTRAINT ck_task_series_interval_days_positive",
        "ALTER TABLE task_series DROP CONSTRAINT ck_task_series_frequency",
        "ALTER TABLE task_series DROP COLUMN interval_days",
        (
            "ALTER TABLE task_series ADD CONSTRAINT ck_task_series_frequency_daily"
            " CHECK (frequency = 'daily')"
        ),
        (
            "ALTER TABLE task_series ADD CONSTRAINT ck_task_series_frequency"
            " CHECK (frequency IN ('daily'))"
        ),
    ]


def test_generation_index_migration_chain_and_materialized_model_index() -> None:
    """Chain the index migration and mirror its predicate in the ORM metadata."""
    migration = _load_generation_index_migration()
    assert migration.revision == "0004_task_series_generation_idx"
    assert migration.down_revision == "0003_task_management"

    table = Base.metadata.tables["task_series"]
    index = next(
        index
        for index in table.indexes
        if index.name == "ix_task_series_materialized_through_active"
    )
    assert [column.name for column in index.columns] == ["materialized_through"]
    assert index.dialect_options["postgresql"]["where"] is not None


def test_migration_revision_ids_fit_alembic_version_column() -> None:
    """Keep every revision identifier within Alembic's VARCHAR(32) version column."""
    for path in sorted(Path("alembic/versions").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"migration_{path.stem}", path)
        assert spec is not None
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        assert len(module.revision) <= 32, f"{path.name}: {module.revision}"
        if module.down_revision is not None:
            assert len(module.down_revision) <= 32, f"{path.name}: {module.down_revision}"


def test_migration_revision_chain() -> None:
    """Chain the task-management migration after Telegram auth."""
    migration = _load_migration()
    assert migration.revision == "0003_task_management"
    assert migration.down_revision == "0002_telegram_auth"


def test_migration_seeds_fifteen_unique_colors() -> None:
    """Seed the fifteen default palette colors with unique slugs."""
    migration = _load_migration()
    assert len(migration.SEED_COLORS) == 15
    assert [row["slug"] for row in migration.SEED_COLORS][0] == "grape"
    assert len({row["slug"] for row in migration.SEED_COLORS}) == 15
    for row in migration.SEED_COLORS:
        assert len(row["hex"]) == 7 and row["hex"].startswith("#")


def test_palette_admin_is_bound_to_model() -> None:
    """Bind the palette admin view to its ORM model and identity."""
    assert ColorPaletteAdmin.model is ColorPalette
    assert ColorPaletteAdmin.identity == "color-palette"


def test_migration_seed_matches_spec_table_exactly() -> None:
    """Seed exactly the fifteen palette tuples defined by the specification."""
    migration = _load_migration()
    actual = [
        (row["sort_order"], row["slug"], row["name"], row["hex"]) for row in migration.SEED_COLORS
    ]
    assert actual == [
        (1, "grape", "Виноградный", "#BB6BD9"),
        (2, "blue", "Синий", "#2F80ED"),
        (3, "sky", "Голубой", "#56CCF2"),
        (4, "teal", "Бирюзовый", "#2D9CDB"),
        (5, "green", "Зелёный", "#27AE60"),
        (6, "mint", "Мятный", "#6FCF97"),
        (7, "lime", "Лаймовый", "#B4D455"),
        (8, "yellow", "Жёлтый", "#F2C94C"),
        (9, "orange", "Оранжевый", "#F2994A"),
        (10, "red", "Красный", "#EB5757"),
        (11, "coral", "Коралловый", "#F26B5B"),
        (12, "pink", "Розовый", "#F178B6"),
        (13, "purple", "Фиолетовый", "#9B51E0"),
        (14, "indigo", "Индиго", "#5B6CFF"),
        (15, "gray", "Серый", "#828282"),
    ]


def test_migration_0007_chain_and_revision_length() -> None:
    """Chain lazy recurring tasks directly after the Telegram Bot API revision."""
    migration = _load_lazy_migration()
    assert migration.revision == "0007_lazy_recurring_tasks"
    assert migration.down_revision == "0006_telegram_bot_api_version"
    assert len(migration.revision) <= 32


def test_migration_0007_backfills_series_and_tasks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Backfill repeat rules, task occurrence identity, and reminder scope."""
    migration = _load_lazy_migration()
    statements = _render_migration_sql(migration, monkeypatch, migration.upgrade)
    sql = "\n".join(statements)

    assert "repeat_period = 'day'" in sql
    assert "LEAST(interval_days, 99)" in sql
    assert "repeat_end_type" in sql
    assert "repeat_until = ends_on" in sql
    assert "materialized_through = now()" in sql
    assert "original_occurrence_on" in sql
    assert "overridden_fields" in sql
    assert "single_shot" in sql


def test_migration_0007_preserves_existing_reminder_timezone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Backfill only single_shot on reminders and never rewrite their timezone."""
    migration = _load_lazy_migration()
    statements = _render_migration_sql(migration, monkeypatch, migration.upgrade)
    reminder_updates = [
        statement for statement in statements if statement.startswith("UPDATE task_reminders")
    ]
    assert reminder_updates
    assert all("timezone" not in statement for statement in reminder_updates)
    assert any("single_shot = true" in statement for statement in reminder_updates)


def test_migration_0007_deletes_future_eager_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Physically remove future open eager rows before tightening constraints."""
    migration = _load_lazy_migration()
    statements = _render_migration_sql(migration, monkeypatch, migration.upgrade)
    deletes = [statement for statement in statements if statement.startswith("DELETE FROM tasks")]
    assert len(deletes) == 1
    delete = deletes[0]
    assert "series_id IS NOT NULL" in delete
    assert "completed_at IS NULL" in delete
    assert "due_at > now()" in delete
    assert "deleted_at IS NULL" in delete


def test_migration_0007_soft_deletes_duplicate_occurrences_before_unique_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Normalize legacy duplicate local dates before the occurrence unique index."""
    migration = _load_lazy_migration()
    statements = _render_migration_sql(migration, monkeypatch, migration.upgrade)
    dedup_positions = [
        position
        for position, statement in enumerate(statements)
        if statement.startswith("UPDATE tasks AS duplicate")
    ]
    assert len(dedup_positions) == 1
    dedup = statements[dedup_positions[0]]
    assert "deleted_at = now()" in dedup
    assert "deletion_batch_id = '00000000-0000-0000-0000-000000000007'::uuid" in dedup
    assert "keeper.series_id = duplicate.series_id" in dedup
    assert "keeper.due_date = duplicate.due_date" in dedup
    assert "keeper.id < duplicate.id" in dedup
    assert dedup.startswith("UPDATE")

    index_position = next(
        position
        for position, statement in enumerate(statements)
        if statement.startswith("CREATE UNIQUE INDEX uq_tasks_series_id_original_occurrence_on")
    )
    assert dedup_positions[0] < index_position


def test_migration_0007_drops_old_columns_and_replaces_unique_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Drop legacy series fields and swap the series/due_at unique key."""
    migration = _load_lazy_migration()
    statements = _render_migration_sql(migration, monkeypatch, migration.upgrade)
    sql = "\n".join(statements)

    for column in ("frequency", "interval_days", "ends_on", "generated_through"):
        drop_column = f"DROP COLUMN {column}"
        assert any(
            statement.startswith("ALTER TABLE task_series") and drop_column in statement
            for statement in statements
        ), f"missing {drop_column}"

    assert "DROP INDEX uq_tasks_series_id_due_at" in sql
    assert "CREATE UNIQUE INDEX uq_tasks_series_id_original_occurrence_on" in sql
    assert "CREATE INDEX ix_tasks_user_id_due_date_due_time_id" in sql
    assert "CREATE TABLE task_series_exclusions" in sql


def test_migration_0007_downgrade_renders_lossy_mapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Render the documented lossy downgrade back to daily/periodic fields."""
    migration = _load_lazy_migration()
    assert "lossy" in (migration.downgrade.__doc__ or "").lower()

    statements = _render_migration_sql(migration, monkeypatch, migration.downgrade)
    sql = "\n".join(statements)
    assert "THEN 'daily'" in sql
    assert "ELSE 'periodic'" in sql
    assert "interval_days" in sql
    assert "ends_on = repeat_until" in sql
    assert "generated_through = materialized_through" in sql
    assert "DROP TABLE task_series_exclusions" in sql


def test_migration_0007_downgrade_deduplicates_due_at_before_unique_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Normalize duplicate series due instants before restoring the old unique key."""
    migration = _load_lazy_migration()
    docstring = (migration.downgrade.__doc__ or "").lower()
    assert "lossy" in docstring
    assert "duplicate" in docstring

    statements = _render_migration_sql(migration, monkeypatch, migration.downgrade)
    dedup_positions = [
        position
        for position, statement in enumerate(statements)
        if statement.startswith("UPDATE tasks AS duplicate")
    ]
    assert len(dedup_positions) == 1
    dedup = statements[dedup_positions[0]]
    assert "deleted_at = now()" in dedup
    assert "deletion_batch_id = '00000000-0000-0000-0000-000000000007'::uuid" in dedup
    assert "keeper.series_id = duplicate.series_id" in dedup
    assert "keeper.due_at = duplicate.due_at" in dedup
    assert "keeper.id < duplicate.id" in dedup
    assert "duplicate.deleted_at IS NULL" in dedup

    index_position = next(
        position
        for position, statement in enumerate(statements)
        if statement.startswith("CREATE UNIQUE INDEX uq_tasks_series_id_due_at")
    )
    assert dedup_positions[0] < index_position
