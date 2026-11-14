"""Composition factories for task-management application services."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.ports.collaborators import ReminderSender
from backend.application.ports.task_management import (
    AccountRepository,
    LabelRepository,
    PaletteRepository,
    ProjectRepository,
    ReminderRepository,
    SeriesRepository,
    TaskRepository,
)
from backend.application.ports.unit_of_work import UnitOfWork
from backend.application.task_management.labels import LabelService
from backend.application.task_management.occurrence_catalog import OccurrenceCatalog
from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.palette import PaletteService
from backend.application.task_management.project_reminders import ProjectReminderService
from backend.application.task_management.projects import ProjectService
from backend.application.task_management.reminders import ReminderDispatcher
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_occurrences import TaskOccurrenceService
from backend.application.task_management.task_references import TaskReferences
from backend.application.task_management.tasks import TaskService
from backend.infrastructure.persistence.sqlalchemy.account_repository import (
    SqlAlchemyAccountRepository,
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

__all__ = [
    "MaterializationRuntime",
    "TaskManagementAdapters",
    "TaskManagementServices",
    "build_materialization_runtime",
    "build_palette_service",
    "build_reminder_dispatcher",
    "build_series_service",
    "build_task_management_services",
]

Clock = Callable[[], datetime]
Monotonic = Callable[[], float]


@dataclass(frozen=True)
class TaskManagementAdapters:
    """Concrete aggregate adapters and transaction boundary sharing one session."""

    palette: PaletteRepository
    account: AccountRepository
    projects: ProjectRepository
    labels: LabelRepository
    tasks: TaskRepository
    series: SeriesRepository
    reminders: ReminderRepository
    unit_of_work: UnitOfWork


def _build_task_management_adapters(session: AsyncSession) -> TaskManagementAdapters:
    """
    Select every task-management adapter for the supplied session.

    Purpose:
        Give every API dependency and worker factory one adapter graph so
        services, repositories, and the unit of work share one session.

    Args:
        session: Request- or job-scoped async session owning the transaction.

    Returns:
        TaskManagementAdapters: Palette, account, project, label, task, series,
            and reminder adapters plus the unit of work bound to ``session``.

    Notes:
        - Constructing adapters performs no I/O and opens no transaction.
        - Does not commit or flush.
    """
    return TaskManagementAdapters(
        palette=SqlAlchemyPaletteRepository(session),
        account=SqlAlchemyAccountRepository(session),
        projects=SqlAlchemyProjectRepository(session),
        labels=SqlAlchemyLabelRepository(session),
        tasks=SqlAlchemyTaskRepository(session),
        series=SqlAlchemySeriesRepository(session),
        reminders=SqlAlchemyReminderRepository(session),
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )


@dataclass(frozen=True)
class TaskManagementServices:
    """Application services built over one session and one unit of work."""

    palette: PaletteService
    projects: ProjectService
    labels: LabelService
    series: SeriesService
    tasks: TaskService
    task_mutations: TaskMutationService
    occurrence_catalog: OccurrenceCatalog
    occurrence_materializer: OccurrenceMaterializer
    task_occurrence_service: TaskOccurrenceService


def build_task_management_services(
    session: AsyncSession,
    *,
    clock: Clock | None = None,
) -> TaskManagementServices:
    """
    Build the complete task-management service graph for one session.

    Purpose:
        Give API and worker entrypoints one place that selects concrete
        adapters and shares one unit of work across every service.

    Args:
        session: Request- or job-scoped async session owning the transaction.
        clock: Current-time provider. Defaults to the service UTC clock.

    Returns:
        TaskManagementServices: Palette, project, label, series, task,
            task-mutation, occurrence-catalog, occurrence-materializer, and
            task-occurrence services wired over the supplied session.

    Notes:
        - Every aggregate adapter and the unit of work share the same session
          through ``TaskManagementAdapters``.
        - The task services receive the aggregate project repository as their
          project reader so the today-progress aggregate is available.
        - Task details, reference validation, one occurrence catalog, and one
          occurrence materializer are shared between query, mutation, and
          occurrence services.
        - Does not commit, flush, or open a transaction.
    """
    adapters = _build_task_management_adapters(session)

    palette = PaletteService(adapters.palette)
    projects = ProjectService(
        adapters.projects,
        palette,
        ProjectReminderService(adapters.reminders),
        clock=clock,
    )
    labels = LabelService(adapters.labels, palette, clock=clock)
    references = TaskReferences(adapters.projects, adapters.labels, adapters.account)
    details = TaskDetails(
        adapters.tasks,
        adapters.series,
        adapters.projects,
        adapters.reminders,
    )
    materializer = OccurrenceMaterializer(
        adapters.series,
        adapters.tasks,
        adapters.reminders,
        adapters.projects,
    )
    catalog = OccurrenceCatalog(
        adapters.series,
        adapters.tasks,
        adapters.projects,
        details,
    )
    series = SeriesService(
        adapters.series,
        adapters.tasks,
        adapters.reminders,
        references,
        adapters.unit_of_work,
        clock=clock,
    )
    tasks = TaskService(
        adapters.tasks,
        adapters.reminders,
        adapters.projects,
        references,
        details,
        adapters.unit_of_work,
        clock=clock,
        series_repository=adapters.series,
        series_service=series,
        occurrence_materializer=materializer,
        occurrence_catalog=catalog,
    )
    task_mutations = TaskMutationService(
        adapters.tasks,
        adapters.series,
        adapters.reminders,
        references,
        details,
        series,
        adapters.unit_of_work,
        clock=clock,
    )
    task_occurrences = TaskOccurrenceService(
        adapters.tasks,
        adapters.series,
        materializer,
        task_mutations,
        series,
        catalog,
        details,
        clock=clock,
    )
    return TaskManagementServices(
        palette=palette,
        projects=projects,
        labels=labels,
        series=series,
        tasks=tasks,
        task_mutations=task_mutations,
        occurrence_catalog=catalog,
        occurrence_materializer=materializer,
        task_occurrence_service=task_occurrences,
    )


def build_series_service(
    session: AsyncSession,
    *,
    clock: Clock | None = None,
) -> SeriesService:
    """
    Build a compatibility series-service factory for tests.

    Purpose:
        Provide a test-facing factory that selects the aggregate adapters and
        shared unit of work; API request handling uses
        ``build_task_management_services`` instead.

    Args:
        session: Request-scoped async session owning the transaction.
        clock: Current-time provider. Defaults to the service UTC clock.

    Returns:
        SeriesService: Series service wired over the supplied session.

    Notes:
        - Only tests call this factory; production request paths do not.
        - Series, task, reminder, account, project, and label adapters and the
          unit of work all share the same session through
          ``TaskManagementAdapters``.
        - Does not commit, flush, or open a transaction.
    """
    adapters = _build_task_management_adapters(session)
    references = TaskReferences(adapters.projects, adapters.labels, adapters.account)
    return SeriesService(
        adapters.series,
        adapters.tasks,
        adapters.reminders,
        references,
        adapters.unit_of_work,
        clock=clock,
    )


@dataclass(frozen=True)
class MaterializationRuntime:
    """Occurrence materializer, series candidates, and transaction boundary."""

    materializer: OccurrenceMaterializer
    series_repository: SeriesRepository
    unit_of_work: UnitOfWork


def build_materialization_runtime(session: AsyncSession) -> MaterializationRuntime:
    """
    Build the Taskiq materialization graph for one job-scoped session.

    Purpose:
        Let scheduled occurrence jobs select adapters and the transaction
        boundary through the composition root instead of constructing concrete
        repositories in the task module.

    Args:
        session: Job-scoped async session owning the transaction.

    Returns:
        MaterializationRuntime: Materializer, series candidate reader, and
            transaction boundary sharing ``session``.

    Notes:
        - Every dependency comes from ``TaskManagementAdapters`` so the graph
          matches request-scoped services.
        - Constructing adapters performs no I/O and opens no transaction.
        - Does not flush or commit.
    """
    adapters = _build_task_management_adapters(session)
    return MaterializationRuntime(
        materializer=OccurrenceMaterializer(
            adapters.series,
            adapters.tasks,
            adapters.reminders,
            adapters.projects,
        ),
        series_repository=adapters.series,
        unit_of_work=adapters.unit_of_work,
    )


def build_palette_service(session: AsyncSession) -> PaletteService:
    """
    Build a palette service for the admin panel.

    Purpose:
        Select the palette adapter while binding the service to the caller's
        session.

    Args:
        session: Session that owns the palette reads and policy checks.

    Returns:
        PaletteService: Palette service wired over the supplied session.

    Notes:
        - Only ``admin/views.py`` consumes this factory.
        - The service never commits; the caller owns the transaction boundary.
    """
    return PaletteService(SqlAlchemyPaletteRepository(session))


def build_reminder_dispatcher(
    session: AsyncSession,
    sender: ReminderSender,
    *,
    clock: Clock | None = None,
    monotonic: Monotonic | None = None,
) -> ReminderDispatcher:
    """
    Build the reminder dispatcher for a Taskiq delivery job.

    Purpose:
        Give the delivery entrypoint one factory that selects the aggregate
        readers, the shared unit of work, and the configured sender.

    Args:
        session: Job-scoped async session owning the transaction.
        sender: Telegram-like message sender.
        clock: Current-time provider. Defaults to the dispatcher UTC clock.
        monotonic: Monotonic time provider used for the dispatch deadline.
            Defaults to ``time.monotonic``.

    Returns:
        ReminderDispatcher: Dispatcher wired over the supplied session.

    Notes:
        - Reminder, task, series, project, palette, and account adapters and the
          unit of work all share the same session through
          ``TaskManagementAdapters``.
        - Does not commit, flush, or open a transaction.
    """
    adapters = _build_task_management_adapters(session)
    return ReminderDispatcher(
        adapters.reminders,
        adapters.tasks,
        adapters.series,
        adapters.projects,
        adapters.palette,
        adapters.account,
        adapters.unit_of_work,
        sender,
        clock=clock,
        monotonic=monotonic,
    )
