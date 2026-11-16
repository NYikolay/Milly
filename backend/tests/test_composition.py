"""Tests for the single composition root used by API and Taskiq entrypoints."""

from __future__ import annotations

from dataclasses import fields
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest
import redis.asyncio
from fastapi import Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

import backend.composition.auth as auth_composition
import backend.composition.task_management as task_management_composition
import backend.domain.enums as domain_enums
from backend.api.deps import (
    get_current_access,
    get_label_service,
    get_palette_service,
    get_project_service,
    get_series_service,
    get_task_management_services,
    get_task_mutation_service,
    get_task_occurrence_service,
    get_task_service,
)
from backend.application.auth.service import AuthService
from backend.application.bot_registration.service import BotRegistrationService
from backend.application.task_management.labels import LabelService
from backend.application.task_management.occurrence_catalog import OccurrenceCatalog
from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.palette import PaletteService
from backend.application.task_management.project_reminders import ProjectReminderService
from backend.application.task_management.projects import ProjectService
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_occurrences import TaskOccurrenceService
from backend.application.task_management.tasks import TaskService
from backend.application.topics.service import TopicService
from backend.composition.auth import (
    build_auth_service,
    build_bot_request_verifier,
    build_token_verifier,
)
from backend.composition.bot_registration import build_bot_registration_service
from backend.composition.task_management import (
    TaskManagementAdapters,
    _build_task_management_adapters,
    build_materialization_runtime,
    build_palette_service,
    build_reminder_dispatcher,
    build_series_service,
    build_task_management_services,
)
from backend.composition.topics import build_topic_service
from backend.core.config import Settings
from backend.domain.entities import TaskSeries
from backend.infrastructure.auth.bot_hmac import HmacBotRequestVerifier
from backend.infrastructure.auth.tokens import JwtTokenVerifier, create_access_token
from backend.infrastructure.persistence.sqlalchemy.account_repository import (
    SqlAlchemyAccountRepository,
)
from backend.infrastructure.persistence.sqlalchemy.auth_repository import (
    SqlAlchemyAuthRepository,
)
from backend.infrastructure.persistence.sqlalchemy.label_repository import (
    SqlAlchemyLabelRepository,
)
from backend.infrastructure.persistence.sqlalchemy.palette_repository import (
    SqlAlchemyPaletteRepository,
)
from backend.infrastructure.persistence.sqlalchemy.project_repository import (
    SqlAlchemyProjectRepository,
)
from backend.infrastructure.persistence.sqlalchemy.reminder_repository import (
    SqlAlchemyReminderRepository,
)
from backend.infrastructure.persistence.sqlalchemy.series_repository import (
    SqlAlchemySeriesRepository,
)
from backend.infrastructure.persistence.sqlalchemy.task_repository import (
    SqlAlchemyTaskRepository,
)
from backend.infrastructure.persistence.sqlalchemy.unit_of_work import (
    SqlAlchemyUnitOfWork,
)
from tests.task_management_fakes import FakeSender, fixed_now

LEGACY_GENERATION_MODULES = (
    Path("src/backend/application/task_management/series_generation.py"),
    Path("src/backend/application/task_management/series_materializer.py"),
    Path("src/backend/application/task_management/series_reminders.py"),
    Path("src/backend/tasks/generation.py"),
)


class RecordingSession:
    """Minimal session double used to prove adapter and UoW sharing."""


class FakeState:
    """Application-state double exposing settings and the auth dependencies."""

    def __init__(self, settings: Settings) -> None:
        """Store the settings and adapters read by the auth dependencies."""
        self.settings = settings
        self.token_verifier = build_token_verifier(settings)
        self.bot_request_verifier = None


class FakeApp:
    """Application double exposing the state attribute used by dependencies."""

    def __init__(self, settings: Settings) -> None:
        """Build the state container with the supplied settings."""
        self.state = FakeState(settings)
        self.headers: dict[str, str] = {}
        self.app = self

    def __getattr__(self, name: str) -> object:
        """Expose only the state attribute required by dependencies."""
        raise AttributeError(name)


def make_settings() -> Settings:
    """Build deterministic settings with a bot token and JWT secret."""
    return Settings(
        _env_file=None,
        telegram_bot_token="123:secret",
        auth_jwt_secret="a" * 32,
    )


def make_session() -> AsyncSession:
    """Build a typed recording session double."""
    return cast(AsyncSession, RecordingSession())


def make_request(settings: Settings) -> Request:
    """Build a request double carrying application settings."""
    return cast(Request, FakeApp(settings))


def test_task_composition_uses_one_session_and_shared_uow() -> None:
    """API and worker builders choose the same aggregate adapters."""
    session = make_session()

    services = build_task_management_services(session, clock=fixed_now)

    assert isinstance(services.palette, PaletteService)
    assert isinstance(services.projects, ProjectService)
    assert isinstance(services.labels, LabelService)
    assert isinstance(services.series, SeriesService)
    assert isinstance(services.tasks, TaskService)
    assert isinstance(services.task_mutations, TaskMutationService)
    assert isinstance(services.occurrence_catalog, OccurrenceCatalog)
    assert isinstance(services.occurrence_materializer, OccurrenceMaterializer)
    assert isinstance(services.task_occurrence_service, TaskOccurrenceService)
    tasks = cast(Any, services.tasks)
    projects = cast(Any, services.projects)
    series = cast(Any, services.series)
    labels = cast(Any, services.labels)
    palette = cast(Any, services.palette)
    assert tasks._repository is not projects._repository
    assert tasks._unit_of_work is series._unit_of_work
    assert tasks._unit_of_work._session is session
    assert tasks._repository._session is session
    assert series._repository._session is session
    assert projects._repository._session is session
    reminder_commands = cast(Any, projects._reminder_commands)
    assert isinstance(reminder_commands, ProjectReminderService)
    assert isinstance(reminder_commands._repository, SqlAlchemyReminderRepository)
    assert reminder_commands._repository._session is session
    assert labels._repository._session is session
    assert palette._repository._session is session


def test_composition_exposes_occurrence_services() -> None:
    """The composed graph shares one catalog and materializer across services."""
    services = build_task_management_services(make_session(), clock=fixed_now)

    assert isinstance(services.occurrence_catalog, OccurrenceCatalog)
    assert isinstance(services.occurrence_materializer, OccurrenceMaterializer)
    assert isinstance(services.task_occurrence_service, TaskOccurrenceService)
    assert cast(Any, services.tasks)._catalog is services.occurrence_catalog
    assert cast(Any, services.tasks)._materializer is services.occurrence_materializer
    assert cast(Any, services.task_occurrence_service)._catalog is services.occurrence_catalog
    assert (
        cast(Any, services.task_occurrence_service)._materializer
        is services.occurrence_materializer
    )
    assert cast(Any, services.task_occurrence_service)._mutations is services.task_mutations
    assert cast(Any, services.task_occurrence_service)._series_operations is services.series


def test_composition_does_not_expose_series_generation() -> None:
    """The composition root no longer selects the eager generator or materializer."""
    services = build_task_management_services(make_session(), clock=fixed_now)

    assert not hasattr(services, "series_generation")
    assert not hasattr(services, "series_materializer")
    assert not hasattr(task_management_composition, "build_series_generation_service")


def test_task_composition_passes_the_project_repository_as_today_progress_reader() -> None:
    """TaskService receives the aggregate project repository for today progress."""
    services = build_task_management_services(make_session(), clock=fixed_now)

    assert isinstance(services.projects._repository, SqlAlchemyProjectRepository)
    assert services.tasks._project_reader is services.projects._repository


def test_adapter_builder_binds_every_adapter_to_the_session() -> None:
    """The shared adapter builder binds every aggregate adapter and the UoW."""
    session = make_session()

    adapters = _build_task_management_adapters(session)

    assert isinstance(adapters, TaskManagementAdapters)
    assert isinstance(adapters.palette, SqlAlchemyPaletteRepository)
    assert isinstance(adapters.account, SqlAlchemyAccountRepository)
    assert isinstance(adapters.projects, SqlAlchemyProjectRepository)
    assert isinstance(adapters.labels, SqlAlchemyLabelRepository)
    assert isinstance(adapters.tasks, SqlAlchemyTaskRepository)
    assert isinstance(adapters.series, SqlAlchemySeriesRepository)
    assert isinstance(adapters.reminders, SqlAlchemyReminderRepository)
    assert isinstance(adapters.unit_of_work, SqlAlchemyUnitOfWork)
    for adapter in (
        adapters.palette,
        adapters.account,
        adapters.projects,
        adapters.labels,
        adapters.tasks,
        adapters.series,
        adapters.reminders,
        adapters.unit_of_work,
    ):
        assert cast(Any, adapter)._session is session


def test_task_management_builders_consume_the_shared_adapter_builder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """API and worker factories build every adapter through one adapter helper."""
    session = make_session()
    adapters = _build_task_management_adapters(session)
    calls: list[AsyncSession] = []

    def recording_builder(supplied: AsyncSession) -> TaskManagementAdapters:
        """Record the session and return the prepared adapter graph."""
        calls.append(supplied)
        return adapters

    monkeypatch.setattr(
        task_management_composition,
        "_build_task_management_adapters",
        recording_builder,
    )

    services = build_task_management_services(session, clock=fixed_now)
    series_service = build_series_service(session, clock=fixed_now)
    runtime = build_materialization_runtime(session)
    dispatcher = build_reminder_dispatcher(
        session,
        FakeSender(),
        clock=fixed_now,
        monotonic=lambda: 0.0,
    )

    assert calls == [session, session, session, session]
    assert cast(Any, services.tasks)._repository is adapters.tasks
    assert cast(Any, services.series)._repository is adapters.series
    assert cast(Any, services.task_occurrence_service)._tasks is adapters.tasks
    assert cast(Any, series_service)._repository is adapters.series
    assert runtime.series_repository is adapters.series
    assert runtime.unit_of_work is adapters.unit_of_work
    assert cast(Any, runtime.materializer)._series_repository is adapters.series
    assert dispatcher._reminder_repository is adapters.reminders


def test_series_builder_uses_the_account_and_aggregate_adapters() -> None:
    """The series builder wires series, task, reminder, reference, and project ports."""
    session = make_session()

    service = build_series_service(session, clock=fixed_now)

    references = cast(Any, service._references)
    assert isinstance(service._repository, SqlAlchemySeriesRepository)
    assert isinstance(service._task_repository, SqlAlchemyTaskRepository)
    assert isinstance(service._reminder_repository, SqlAlchemyReminderRepository)
    assert isinstance(references._account_repository, SqlAlchemyAccountRepository)
    assert isinstance(references._label_reader, SqlAlchemyLabelRepository)
    assert isinstance(service._unit_of_work, SqlAlchemyUnitOfWork)
    assert service._unit_of_work._session is session
    assert not hasattr(service, "_materializer")


def test_materialization_runtime_uses_the_composition_root() -> None:
    """The materialization job runtime is built from the shared adapter graph."""
    session = make_session()

    runtime = build_materialization_runtime(session)

    assert isinstance(runtime.materializer, OccurrenceMaterializer)
    assert isinstance(runtime.series_repository, SqlAlchemySeriesRepository)
    assert isinstance(runtime.unit_of_work, SqlAlchemyUnitOfWork)
    assert runtime.series_repository._session is session
    assert runtime.unit_of_work._session is session
    assert cast(Any, runtime.materializer)._series_repository._session is session
    assert cast(Any, runtime.materializer)._task_repository._session is session
    assert cast(Any, runtime.materializer)._reminder_repository._session is session
    assert cast(Any, runtime.materializer)._project_repository._session is session


def test_dispatcher_builder_uses_aggregate_readers_and_sender() -> None:
    """The delivery builder wires reminder, reader, account, UoW, and sender ports."""
    session = make_session()
    sender = FakeSender()

    dispatcher = build_reminder_dispatcher(
        session,
        sender,
        clock=fixed_now,
        monotonic=lambda: 0.0,
    )

    assert isinstance(dispatcher._reminder_repository, SqlAlchemyReminderRepository)
    assert isinstance(dispatcher._task_reader, SqlAlchemyTaskRepository)
    assert isinstance(dispatcher._series_reader, SqlAlchemySeriesRepository)
    assert isinstance(dispatcher._project_reader, SqlAlchemyProjectRepository)
    assert isinstance(dispatcher._account_repository, SqlAlchemyAccountRepository)
    assert isinstance(dispatcher._unit_of_work, SqlAlchemyUnitOfWork)
    assert dispatcher._unit_of_work._session is session
    assert dispatcher._sender is sender


def test_palette_builder_binds_the_supplied_session() -> None:
    """The admin factory binds a palette service to the caller's session."""
    session = make_session()

    service = build_palette_service(session)

    assert isinstance(service, PaletteService)
    assert isinstance(service._repository, SqlAlchemyPaletteRepository)
    assert service._repository._session is session


def test_topic_composition_builds_service() -> None:
    """Build the topic service over the supplied session."""
    service = build_topic_service(RecordingSession())  # type: ignore[arg-type]
    assert isinstance(service, TopicService)


def test_bot_registration_composition_builds_service() -> None:
    """Build the bot registration service over the supplied session."""
    session = make_session()

    service = build_bot_registration_service(session)

    assert isinstance(service, BotRegistrationService)
    assert isinstance(service._repository, SqlAlchemyAuthRepository)
    assert service._repository._session is session


def test_auth_composition_builds_auth_service() -> None:
    """Auth composition maps settings and selects the auth adapters."""
    session = make_session()
    settings = make_settings()

    service = build_auth_service(session, settings, clock=fixed_now)

    assert isinstance(service, AuthService)
    assert service._repository.__class__.__name__ == "SqlAlchemyAuthRepository"
    assert isinstance(service._unit_of_work, SqlAlchemyUnitOfWork)
    assert service._unit_of_work._session is session
    assert service._settings.telegram_bot_token == "123:secret"
    assert service._settings.auth_jwt_secret == "a" * 32
    assert service._settings.auth_jwt_issuer == settings.auth_jwt_issuer
    assert (
        service._settings.telegram_init_data_max_age_seconds
        == settings.telegram_init_data_max_age_seconds
    )
    assert service._token_issuer.__class__.__name__ == "JwtTokenIssuer"
    assert service._validator.__class__.__name__ == "PydanticInitDataValidator"


async def test_api_services_share_one_request_graph() -> None:
    """All task-management services come from one cached, shared graph."""
    session = make_session()
    services = await get_task_management_services(session)
    projects = await get_project_service(services)
    labels = await get_label_service(services)
    series = await get_series_service(services)
    tasks = await get_task_service(services)
    mutations = await get_task_mutation_service(services)
    occurrences = await get_task_occurrence_service(services)

    assert cast(Any, projects)._repository is cast(Any, services.projects)._repository
    assert cast(Any, labels)._repository is cast(Any, services.labels)._repository
    assert cast(Any, series) is services.series
    assert cast(Any, tasks) is services.tasks
    assert cast(Any, mutations) is services.task_mutations
    assert cast(Any, occurrences) is services.task_occurrence_service
    assert cast(Any, tasks)._unit_of_work is cast(Any, services.task_mutations)._unit_of_work


async def test_api_service_dependencies_use_the_composition_root() -> None:
    """API dependencies build application services from composition factories."""
    session = make_session()

    services = await get_task_management_services(session)
    palette = await get_palette_service(services)
    projects = await get_project_service(services)
    labels = await get_label_service(services)
    series = await get_series_service(services)
    tasks = await get_task_service(services)

    assert isinstance(palette, PaletteService)
    assert isinstance(projects, ProjectService)
    assert isinstance(labels, LabelService)
    assert isinstance(series, SeriesService)
    assert isinstance(tasks, TaskService)
    assert cast(Any, palette) is services.palette
    assert cast(Any, projects) is services.projects
    assert cast(Any, labels) is services.labels
    assert cast(Any, series) is services.series
    assert cast(Any, tasks) is services.tasks
    assert cast(Any, palette)._repository._session is session
    assert cast(Any, projects)._repository._session is session
    assert cast(Any, labels)._repository._session is session
    assert cast(Any, series)._unit_of_work._session is session
    assert cast(Any, tasks)._unit_of_work._session is session
    assert cast(Any, tasks)._project_reader.__class__ is SqlAlchemyProjectRepository


async def test_auth_dependency_uses_auth_composition() -> None:
    """The auth dependency builds AuthService with mapped application settings."""
    settings = make_settings()
    session = make_session()

    from backend.api.deps import get_auth_service

    service = await get_auth_service(make_request(settings), session)

    assert isinstance(service, AuthService)
    assert cast(Any, service)._unit_of_work._session is session
    secret = settings.auth_jwt_secret
    assert secret is not None
    assert service._settings.auth_jwt_secret == secret.get_secret_value()


def test_auth_composition_builds_a_token_verifier() -> None:
    """Auth composition selects the JWT verifier adapter."""
    verifier = build_token_verifier(make_settings())

    assert isinstance(verifier, JwtTokenVerifier)


async def test_current_access_uses_the_app_state_token_verifier() -> None:
    """The bearer branch verifies tokens through the composed port."""
    settings = make_settings()
    service = build_auth_service(make_session(), settings)
    token, _ = create_access_token(
        7,
        11,
        7007,
        settings=settings,
        now=datetime.now(UTC),
    )

    principal = await get_current_access(
        make_request(settings),
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
        service,
    )

    assert principal.user_id == 7
    assert principal.telegram_id == 7007
    assert principal.auth_method == "jwt"


def test_build_bot_request_verifier_returns_none_without_secret() -> None:
    """Skip Redis and the HMAC adapter when no bot secret is configured."""
    redis_client, verifier = build_bot_request_verifier(make_settings())

    assert redis_client is None
    assert verifier is None


async def test_build_bot_request_verifier_builds_hmac_adapter() -> None:
    """Build the Redis nonce store and HMAC verifier when a secret is set."""
    settings = Settings(
        _env_file=None,
        bot_hmac_secret="b" * 32,
        redis_url="redis://localhost:6379/0",
    )

    redis_client, verifier = build_bot_request_verifier(settings)

    assert isinstance(redis_client, redis.asyncio.Redis)
    assert isinstance(verifier, HmacBotRequestVerifier)
    await redis_client.aclose()


async def test_build_bot_request_verifier_uses_normalized_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass the stripped bot HMAC secret to the verifier adapter."""
    captured_secrets: list[str] = []

    class RecordingVerifier:
        """Verifier double capturing the secret supplied by composition."""

        def __init__(
            self,
            *,
            secret: str,
            max_clock_skew_seconds: int,
            nonce_store: object,
        ) -> None:
            """Record the composition inputs."""
            captured_secrets.append(secret)

    monkeypatch.setattr(
        auth_composition,
        "HmacBotRequestVerifier",
        RecordingVerifier,
    )
    settings = Settings(
        _env_file=None,
        bot_hmac_secret=f"  {'b' * 32}\n",
        redis_url="redis://localhost:6379/0",
    )

    redis_client, verifier = build_bot_request_verifier(settings)

    assert captured_secrets == ["b" * 32]
    assert isinstance(verifier, RecordingVerifier)
    assert redis_client is not None
    await redis_client.aclose()


def test_taskiq_entrypoints_use_the_composition_root() -> None:
    """Taskiq entrypoints build services through composition, not adapters."""
    materialization = Path("src/backend/tasks/materialization.py").read_text()
    delivery = Path("src/backend/tasks/delivery.py").read_text()

    assert "build_materialization_runtime" in materialization
    assert "SqlAlchemy" not in materialization
    assert "build_reminder_dispatcher" in delivery
    assert "SqlAlchemy" not in delivery


def test_scheduler_loads_materialization_and_not_generation() -> None:
    """The scheduler imports the lazy materialization jobs, not eager generation."""
    source = Path("src/backend/tasks/scheduler.py").read_text()

    assert "backend.tasks.materialization" in source
    assert "materialize_outdated_occurrences" in source
    assert "materialize_due_occurrence_reminders" in source
    assert "backend.tasks.generation" not in source
    assert "generate_task_series" not in source


def test_old_generation_modules_are_deleted() -> None:
    """Every eager generation module is removed from the source tree."""
    for path in LEGACY_GENERATION_MODULES:
        assert not path.exists(), f"{path} must be removed"


def test_no_legacy_enums_or_series_fields_remain() -> None:
    """Legacy recurrence enums and eager series columns are gone."""
    assert not hasattr(domain_enums, "SeriesFrequency")
    assert not hasattr(domain_enums, "TaskRecurrence")
    field_names = {item.name for item in fields(TaskSeries)}
    assert field_names.isdisjoint({"frequency", "interval_days", "ends_on", "generated_through"})


def test_no_generate_task_series_schedule() -> None:
    """No Taskiq module still declares the eager series generation job."""
    for path in Path("src/backend/tasks").glob("*.py"):
        assert "generate_task_series" not in path.read_text(), f"{path}"


def test_fixed_now_is_timezone_aware() -> None:
    """The shared fake clock is deterministic and aware."""
    assert fixed_now().tzinfo is UTC
    assert isinstance(fixed_now(), datetime)
