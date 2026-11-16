# Telegram Bot API Version Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Accept `Telegram.WebApp.version` as a separate optional `bot_api_version` field on Telegram login, persist it in the Telegram profile, and return it in profile responses without touching `initData` validation.

**Architecture:** The API schema passes an optional string through `AuthService.login` into the auth repository, which writes it to a new nullable `telegram_profiles.bot_api_version` column. The field is added to the domain entity, ORM model, mappers, and response schema; an Alembic migration adds the column.

**Tech Stack:** Python 3.14, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, pytest.

**Spec:** `docs/superpowers/specs/2026-11-12-telegram-bot-api-version-design.md`

## Global Constraints

- Field name is `bot_api_version` everywhere (request, domain, ORM, response).
- Request field: optional string, `min_length=1`, `max_length=16`, no regex.
- Column type: `String(16)`, nullable.
- On update, `bot_api_version=None` must preserve the stored value; non-`None` overwrites it.
- Do not modify `initData` parsing, HMAC verification, or `TelegramUser` (the validated init-data DTO).
- No new runtime or dev dependencies.
- Every new/changed function, method, and class needs an English docstring consistent with actual behavior.
- Do not commit unless the human partner explicitly asks. Run the listed verification commands instead.

## Review Focus

- Old clients that omit `bot_api_version` keep logging in successfully and do not corrupt stored values.
- A value longer than 16 characters is rejected with a 422 validation envelope before the service runs.
- Non-numeric values such as `8.0-beta+1` are accepted and stored verbatim.
- Re-login without the field preserves the previously stored version.
- Invalid `init_data` remains rejected even when `bot_api_version` is supplied.

---

### Task 1: Persist `bot_api_version` in the Telegram profile entity

**Files:**
- Modify: `src/backend/domain/entities.py:21-36`
- Modify: `src/backend/models/telegram_profile.py:14-41`
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/mappers.py:79-137`
- Test: `tests/test_auth_models.py:30-37`
- Test: `tests/test_sqlalchemy_mappers.py:131-174`

**Interfaces:**
- Consumes: nothing new.
- Produces: `TelegramProfile.bot_api_version: str | None = None`; ORM column `TelegramProfile.bot_api_version`; `profile_to_entity`/`apply_profile` copy the field.

- [ ] **Step 1: Write the failing entity and mapper tests**

In `tests/test_auth_models.py`, import `String` from `sqlalchemy` and extend `test_telegram_profile_column_types_and_defaults`:

```python
def test_telegram_profile_column_types_and_defaults() -> None:
    table = Base.metadata.tables["telegram_profiles"]
    assert isinstance(table.c.telegram_id.type, BigInteger)
    assert isinstance(table.c.bot_api_version.type, String)
    assert table.c.bot_api_version.type.length == 16
    assert table.c.bot_api_version.nullable is True
    assert table.c.is_premium.nullable is False
    server_default = table.c.is_premium.server_default
    assert isinstance(server_default, DefaultClause)
    assert str(server_default.arg) == "false"
```

In `tests/test_sqlalchemy_mappers.py`, add the field to the row constructor and to the `changes` map in `test_profile_mapper_round_trip_preserves_persisted_fields`:

```python
    row = TelegramProfileRow(
        id=1,
        user_id=7,
        telegram_id=123,
        is_bot=False,
        first_name="Ada",
        last_name="Lovelace",
        username="ada",
        language_code="en",
        is_premium=True,
        added_to_attachment_menu=False,
        allows_write_to_pm=True,
        photo_url="https://example.test/ada.png",
        bot_api_version="8.0",
    )
```

```python
            "photo_url": None,
            "bot_api_version": "9.1",
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_auth_models.py tests/test_sqlalchemy_mappers.py tests/test_domain_entities.py -q`

Expected: FAIL because `bot_api_version` is not an ORM column and the domain entity has no such field.

- [ ] **Step 3: Implement the field and mappings**

Add to `TelegramProfile` in `src/backend/domain/entities.py` after `language_code`:

```python
    bot_api_version: str | None = None
```

Add to `TelegramProfile` in `src/backend/models/telegram_profile.py` after `language_code`:

```python
    bot_api_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
```

In `src/backend/infrastructure/persistence/sqlalchemy/mappers.py`, pass `bot_api_version=row.bot_api_version` in `profile_to_entity` and add `row.bot_api_version = entity.bot_api_version` in `apply_profile`. Extend the `apply_profile` docstring if its field list changes.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_auth_models.py tests/test_sqlalchemy_mappers.py tests/test_domain_entities.py -q`

Expected: PASS.

---

### Task 2: Accept and forward `bot_api_version` during login

**Files:**
- Modify: `src/backend/api/auth/schemas.py:12-15`
- Modify: `src/backend/api/routes/auth.py:43-83`
- Modify: `src/backend/application/auth/service.py:88-160`
- Modify: `src/backend/application/ports/auth.py:74-120`
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/auth_repository.py:102-188`
- Test: `tests/test_auth_api.py:71-121`
- Test: `tests/test_auth_service.py:238-259`
- Test: `tests/test_auth_repository.py:328-417`

**Interfaces:**
- Consumes: `TelegramProfile.bot_api_version` from Task 1.
- Produces:
  - `TelegramAuthRequest.bot_api_version: str | None`
  - `AuthService.login(self, raw_init_data: str, *, bot_api_version: str | None = None) -> LoginResult`
  - `AuthRepository.create_user_with_profile(self, data: TelegramUser, *, bot_api_version: str | None = None) -> TelegramIdentity`
  - `AuthRepository.update_profile(self, profile: TelegramProfile, data: TelegramUser, *, bot_api_version: str | None = None) -> None`

- [ ] **Step 1: Write the failing API tests**

In `tests/test_auth_api.py`, add `self.login_versions: list[str | None] = []` to `FakeAuthService.__init__`, and change its `login` method to:

```python
    async def login(
        self,
        raw_init_data: str,
        *,
        bot_api_version: str | None = None,
    ) -> LoginResult:
        """Record a login call and return or raise the prepared outcome."""
        self.login_calls += 1
        self.login_versions.append(bot_api_version)
        if self.login_error is not None:
            raise self.login_error
        return self.result
```

Add these tests:

```python
async def test_login_forwards_bot_api_version(
    auth_client: AsyncClient,
    fake_service: FakeAuthService,
) -> None:
    """Pass the client-reported Bot API version to the auth service."""
    response = await auth_client.post(
        "/api/v1/auth/telegram",
        json={"init_data": "valid", "bot_api_version": "8.0"},
    )
    assert response.status_code == 200
    assert fake_service.login_versions == ["8.0"]


async def test_login_without_bot_api_version_passes_none(
    auth_client: AsyncClient,
    fake_service: FakeAuthService,
) -> None:
    """Keep older clients working when the optional version is omitted."""
    response = await auth_client.post(
        "/api/v1/auth/telegram",
        json={"init_data": "valid"},
    )
    assert response.status_code == 200
    assert fake_service.login_versions == [None]


async def test_login_accepts_non_numeric_bot_api_version(
    auth_client: AsyncClient,
    fake_service: FakeAuthService,
) -> None:
    """Store client version strings verbatim without format validation."""
    response = await auth_client.post(
        "/api/v1/auth/telegram",
        json={"init_data": "valid", "bot_api_version": "8.0-beta+1"},
    )
    assert response.status_code == 200
    assert fake_service.login_versions == ["8.0-beta+1"]


async def test_login_rejects_oversized_bot_api_version(
    auth_client: AsyncClient,
    fake_service: FakeAuthService,
) -> None:
    """Reject versions longer than the column limit before calling the service."""
    response = await auth_client.post(
        "/api/v1/auth/telegram",
        json={"init_data": "valid", "bot_api_version": "x" * 17},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert response.json()["details"]["fields"][0]["field"] == "body.bot_api_version"
    assert fake_service.login_calls == 0
```

- [ ] **Step 2: Write the failing service tests**

In `tests/test_auth_service.py`, add two lists to `FakeAuthRepository.__init__`:

```python
        self.created_api_versions: list[str | None] = []
        self.updated_api_versions: list[str | None] = []
```

Change the fake repository methods to:

```python
    async def create_user_with_profile(
        self,
        data: TelegramUser,
        *,
        bot_api_version: str | None = None,
    ) -> TelegramIdentity:
        """Record user creation and return a new identity linked to a new user."""
        self.events.append(("create_user_with_profile", data.id))
        self.created_api_versions.append(bot_api_version)
        user = User(id=42)
        profile = TelegramProfile(
            id=43,
            user_id=42,
            telegram_id=data.id,
            is_bot=data.is_bot,
            first_name=data.first_name,
            is_premium=data.is_premium,
            bot_api_version=bot_api_version,
        )
        user.telegram_profile = profile
        identity = TelegramIdentity(user=user, profile=profile)
        self.identity = identity
        self.user = user
        self.profile = profile
        return identity

    async def update_profile(
        self,
        profile: TelegramProfile,
        data: TelegramUser,
        *,
        bot_api_version: str | None = None,
    ) -> None:
        """Record a profile update request."""
        self.events.append(("update_profile", (profile, data)))
        self.updated_api_versions.append(bot_api_version)
```

Add these tests near the existing login tests:

```python
async def test_login_passes_bot_api_version_to_created_profile() -> None:
    """Forward the client Bot API version when creating a new profile."""
    repository = FakeAuthRepository()
    service = make_service(repository)

    await service.login("raw-init-data", bot_api_version="8.0")

    assert repository.created_api_versions == ["8.0"]


async def test_login_passes_bot_api_version_to_updated_profile() -> None:
    """Forward the client Bot API version when refreshing an existing profile."""
    user, profile = _user_and_profile()
    repository = FakeAuthRepository(identity=TelegramIdentity(user=user, profile=profile))
    service = make_service(repository)

    await service.login("raw-init-data", bot_api_version="8.0")

    assert repository.updated_api_versions == ["8.0"]


async def test_login_rejects_invalid_init_data_even_with_bot_api_version() -> None:
    """The separate version field never bypasses init-data validation."""
    validator = FakeInitDataValidator()
    validator.error = UnauthorizedError("Invalid init data")
    repository = FakeAuthRepository()
    service = make_service(repository, validator=validator)

    with pytest.raises(UnauthorizedError):
        await service.login("raw-init-data", bot_api_version="8.0")

    assert "create_user_with_profile" not in repository.call_names
```

- [ ] **Step 3: Write the failing repository tests**

Add to `tests/test_auth_repository.py`:

```python
async def test_create_user_with_profile_persists_bot_api_version() -> None:
    """Store the client Bot API version on a newly created profile."""
    session = RecordingSession(assigned_ids=[NEW_USER_ID, NEW_PROFILE_ID])
    repository = make_repository(session)

    await repository.create_user_with_profile(
        TelegramUser(id=TELEGRAM_ID, first_name="Ivan"),
        bot_api_version="8.0",
    )

    profile_row = cast(TelegramProfileRow, session.added[1])
    assert profile_row.bot_api_version == "8.0"


async def test_update_profile_overwrites_bot_api_version_when_supplied() -> None:
    """Overwrite the stored version when a fresh value is supplied."""
    profile_row = make_profile_row(bot_api_version="7.0")
    profile = profile_to_entity(profile_row)
    session = RecordingSession(get_results=[profile_row])
    repository = make_repository(session)

    await repository.update_profile(
        profile,
        TelegramUser(id=TELEGRAM_ID, first_name="Ivan"),
        bot_api_version="8.0",
    )

    assert profile_row.bot_api_version == "8.0"


async def test_update_profile_preserves_bot_api_version_when_omitted() -> None:
    """Keep the stored version when an older client omits the field."""
    profile_row = make_profile_row(bot_api_version="7.0")
    profile = profile_to_entity(profile_row)
    session = RecordingSession(get_results=[profile_row])
    repository = make_repository(session)

    await repository.update_profile(
        profile,
        TelegramUser(id=TELEGRAM_ID, first_name="Ivan"),
    )

    assert profile_row.bot_api_version == "7.0"
```

- [ ] **Step 4: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_auth_api.py tests/test_auth_service.py tests/test_auth_repository.py -q`

Expected: FAIL because the request schema, service signature, and repository signatures do not accept `bot_api_version`.

- [ ] **Step 5: Implement the API plumbing**

In `src/backend/api/auth/schemas.py`:

```python
class TelegramAuthRequest(BaseModel):
    """Telegram Mini App login request carrying raw init data."""

    init_data: str = Field(min_length=1, max_length=8192)
    bot_api_version: str | None = Field(default=None, min_length=1, max_length=16)
```

In `src/backend/api/routes/auth.py`, update the `telegram_login` call and docstring:

```python
    result = await service.login(
        payload.init_data,
        bot_api_version=payload.bot_api_version,
    )
```

Document `bot_api_version` in the `Args` section of `telegram_login`.

- [ ] **Step 6: Implement the application and repository plumbing**

In `src/backend/application/auth/service.py`, change the signature and pass the value through:

```python
    async def login(
        self,
        raw_init_data: str,
        *,
        bot_api_version: str | None = None,
    ) -> LoginResult:
```

```python
        if identity is None:
            identity = await self._repository.create_user_with_profile(
                data,
                bot_api_version=bot_api_version,
            )
        else:
            await self._repository.update_profile(
                identity.profile,
                data,
                bot_api_version=bot_api_version,
            )
```

Update the `login` docstring with `bot_api_version` in `Args` and a note that it is untrusted client metadata.

In `src/backend/application/ports/auth.py`, update both method signatures and docstrings:

```python
    async def create_user_with_profile(
        self,
        data: TelegramUser,
        *,
        bot_api_version: str | None = None,
    ) -> TelegramIdentity:
```

```python
    async def update_profile(
        self,
        profile: TelegramProfile,
        data: TelegramUser,
        *,
        bot_api_version: str | None = None,
    ) -> None:
```

In `src/backend/infrastructure/persistence/sqlalchemy/auth_repository.py`, update the signatures and bodies:

```python
    async def create_user_with_profile(
        self,
        data: TelegramUser,
        *,
        bot_api_version: str | None = None,
    ) -> TelegramIdentity:
```

```python
        profile_row = TelegramProfileRow(
            user_id=user_row.id,
            telegram_id=data.id,
            is_bot=data.is_bot,
            first_name=data.first_name,
            last_name=data.last_name,
            username=data.username,
            language_code=data.language_code,
            is_premium=data.is_premium,
            added_to_attachment_menu=data.added_to_attachment_menu,
            allows_write_to_pm=data.allows_write_to_pm,
            photo_url=data.photo_url,
            bot_api_version=bot_api_version,
        )
```

```python
    async def update_profile(
        self,
        profile: TelegramProfile,
        data: TelegramUser,
        *,
        bot_api_version: str | None = None,
    ) -> None:
```

```python
        if bot_api_version is not None:
            profile.bot_api_version = bot_api_version
```

Add the conditional before `apply_profile(profile, row)`. Update docstrings to state that `None` preserves the stored version.

- [ ] **Step 7: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_auth_api.py tests/test_auth_service.py tests/test_auth_repository.py -q`

Expected: PASS.

---

### Task 3: Return `bot_api_version` in profile responses

**Files:**
- Modify: `src/backend/api/auth/schemas.py:18-32`
- Modify: `src/backend/api/mappers/auth.py:15-40`
- Test: `tests/test_auth_api.py:30-46,154-166,409-465`

**Interfaces:**
- Consumes: `TelegramProfile.bot_api_version` from Task 1.
- Produces: `TelegramProfileResponse.bot_api_version: str | None`.

- [ ] **Step 1: Write the failing response tests**

In `tests/test_auth_api.py`, set the field in `_login_result`:

```python
    profile = TelegramProfile(
        id=10,
        user_id=1,
        telegram_id=123,
        first_name="Ivan",
        is_premium=False,
        bot_api_version="8.0",
    )
```

Extend `test_login_returns_user_profile`:

```python
    assert body["user"]["telegram_profile"]["bot_api_version"] == "8.0"
```

Extend `test_api_schema_serializes_domain_user`:

```python
    assert body.telegram_profile.bot_api_version == "8.0"
```

Extend `test_auth_mappers_serialize_domain_auth_results`:

```python
    assert login_body.user.telegram_profile.bot_api_version == "8.0"
    assert profile_body.bot_api_version == "8.0"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_auth_api.py -q`

Expected: FAIL because the response schema filters out `bot_api_version` and the mapper does not pass it.

- [ ] **Step 3: Implement the response field and mapper**

In `src/backend/api/auth/schemas.py`, add to `TelegramProfileResponse`:

```python
    bot_api_version: str | None = None
```

In `src/backend/api/mappers/auth.py`, pass it in `profile_response`:

```python
        bot_api_version=profile.bot_api_version,
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_auth_api.py -q`

Expected: PASS.

---

### Task 4: Add the Alembic migration

**Files:**
- Create: `alembic/versions/0006_telegram_bot_api_version.py`
- Test: `tests/test_auth_migration.py`

**Interfaces:**
- Consumes: ORM column from Task 1.
- Produces: revision `0006_telegram_bot_api_version` with `down_revision = "0005_periodic_task_series"`.

- [ ] **Step 1: Write the failing migration test**

Create `tests/test_auth_migration.py`:

```python
from __future__ import annotations

import importlib.util
import io
from pathlib import Path
from types import ModuleType
from typing import Callable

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
    assert downgrade_statements == [
        "ALTER TABLE telegram_profiles DROP COLUMN bot_api_version"
    ]
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `poetry run pytest tests/test_auth_migration.py -q`

Expected: FAIL because the migration file does not exist.

- [ ] **Step 3: Implement the migration**

Create `alembic/versions/0006_telegram_bot_api_version.py`:

```python
"""telegram bot api version

Revision ID: 0006_telegram_bot_api_version
Revises: 0005_periodic_task_series
Create Date: 2026-11-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0006_telegram_bot_api_version"
down_revision: str | None = "0005_periodic_task_series"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """
    Add the nullable Telegram Bot API version column.

    Purpose:
        Persist the client-reported Bot API version from Mini App logins for
        later compatibility analysis.

    Notes:
        - Existing rows remain valid because the column is nullable.
    """
    op.add_column(
        "telegram_profiles",
        sa.Column("bot_api_version", sa.String(length=16), nullable=True),
    )


def downgrade() -> None:
    """
    Drop the Telegram Bot API version column.

    Purpose:
        Revert the schema to the periodic series revision.

    Notes:
        - Destructive: stored version values are lost.
    """
    op.drop_column("telegram_profiles", "bot_api_version")
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `poetry run pytest tests/test_auth_migration.py -q`

Expected: PASS.

---

### Task 5: Full verification

**Files:** none.

- [ ] **Step 1: Run the full test suite**

Run: `poetry run pytest -q`

Expected: all tests pass.

- [ ] **Step 2: Run lint, formatting, and type checks**

Run: `poetry run ruff check .`
Run: `poetry run ruff format --check src tests`
Run: `poetry run mypy src tests`

Expected: no errors.

- [ ] **Step 3: Update the knowledge graph**

Run: `graphify update .`

Expected: command completes successfully.
