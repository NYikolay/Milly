from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from zoneinfo import ZoneInfoNotFoundError

from backend.application.ports.collaborators import ProjectReader
from backend.application.ports.task_management import SeriesRepository, TaskRepository
from backend.application.task_management.task_details import (
    TaskDetails,
    repeat_rule_from_series,
)
from backend.domain.entities import Project, TaskSeries
from backend.domain.task_management.models import (
    RepeatRule,
    TaskFilters,
    VirtualTaskDetail,
)
from backend.domain.task_management.recurrence import (
    is_occurrence,
    occurrence_dates_between,
)

OCCURRENCE_READ_HORIZON_DAYS = 90

__all__ = ["OCCURRENCE_READ_HORIZON_DAYS", "OccurrenceCatalog"]


class OccurrenceCatalog:
    """Projects virtual series occurrences without writing task rows."""

    def __init__(
        self,
        series_repository: SeriesRepository,
        task_repository: TaskRepository,
        project_reader: ProjectReader,
        details: TaskDetails,
    ) -> None:
        """
        Initialize the catalog with read-only persistence and detail ports.

        Purpose:
            Keep virtual projection independent of request handling while
            sharing task-detail assembly with persisted reads.

        Args:
            series_repository: Active-series, exclusion, and label reads.
            task_repository: Materialized occurrence date reads.
            project_reader: Project lifecycle reads used to hide archived and
                deleted project series.
            details: Shared task-detail assembly for virtual occurrences.

        Notes:
            - The catalog never writes task rows and never commits.
        """
        self._series_repository = series_repository
        self._task_repository = task_repository
        self._project_reader = project_reader
        self._details = details

    async def list_virtual(
        self,
        user_id: int,
        *,
        start_on: date,
        end_on: date,
        filters: TaskFilters,
        now: datetime,
    ) -> Sequence[VirtualTaskDetail]:
        """
        List virtual occurrences in an inclusive local date range.

        Purpose:
            Feed the merged task list with projected series dates that are not
            excluded, cut off, ended, or already materialized.

        Args:
            user_id: Owner identifier.
            start_on: Inclusive lower local occurrence date.
            end_on: Inclusive upper local occurrence date.
            filters: Project, priority, status, recurrence, repeat-period,
                text, and archive filters.
            now: Current instant used to hide virtual occurrences that are no
                longer overdue.

        Returns:
            Sequence[VirtualTaskDetail]: Virtual occurrences in repository
                series order and ascending occurrence-date order.

        Notes:
            - Series of archived and deleted projects are skipped even when the
              caller includes archived projects, because their virtual
              occurrences must not exist.
            - ``completed`` status has no virtual items and ``one_off`` selects
              no series.
            - A non-deleted task already holding an ``original_occurrence_on``
              date suppresses that virtual date.
            - Performs no writes and does not commit.
        """
        if filters.recurrence == "one_off" or filters.status == "completed":
            return []
        series_list = await self._series_repository.list_active_series(user_id)
        if not series_list:
            return []
        project_ids = tuple(
            sorted({series.project_id for series in series_list if series.project_id is not None})
        )
        projects_by_id = await self._project_reader.get_projects_by_ids(user_id, project_ids)
        priority_values = {priority.value for priority in filters.priorities}
        lowered_query = filters.query.lower() if filters.query else None
        occurrences: list[VirtualTaskDetail] = []
        for series in series_list:
            if series.deleted_at is not None:
                continue
            if not self._project_is_visible(series, projects_by_id):
                continue
            if filters.project_ids and series.project_id not in filters.project_ids:
                continue
            if priority_values and series.priority not in priority_values:
                continue
            if (
                filters.repeat_period is not None
                and series.repeat_period != filters.repeat_period.value
            ):
                continue
            if lowered_query is not None and not self._matches_query(series, lowered_query):
                continue
            rule = self._repeat_rule(series)
            if rule is None:
                continue
            try:
                dates = occurrence_dates_between(
                    rule,
                    series.starts_on,
                    start_on,
                    end_on,
                )
            except ValueError, OverflowError:
                continue
            if not dates:
                continue
            excluded = await self._series_repository.list_exclusions(
                user_id,
                series.id,
                start_on,
                end_on,
            )
            materialized = await self._task_repository.list_series_due_dates(
                user_id,
                series.id,
                start_on,
                end_on,
            )
            projected_dates = [
                occurrence_on
                for occurrence_on in dates
                if occurrence_on not in excluded
                and occurrence_on not in materialized
                and (series.repeat_cutoff_on is None or occurrence_on < series.repeat_cutoff_on)
            ]
            if not projected_dates:
                continue
            try:
                details = await self._details.virtual_details(
                    user_id,
                    series,
                    projected_dates,
                )
            except ValueError, OverflowError, ZoneInfoNotFoundError:
                continue
            occurrences.extend(
                detail for detail in details if filters.status != "overdue" or detail.due_at < now
            )
        return occurrences

    async def get_virtual(
        self,
        user_id: int,
        series: TaskSeries,
        occurrence_on: date,
        now: datetime,
    ) -> VirtualTaskDetail | None:
        """
        Project one valid virtual occurrence from a series template.

        Purpose:
            Resolve a single occurrence for completion, editing, and detail
            paths without persisting a row.

        Args:
            user_id: Owner identifier.
            series: Candidate series template.
            occurrence_on: Local date on the recurrence grid.
            now: Current instant reserved for occurrence freshness checks.

        Returns:
            VirtualTaskDetail | None: The virtual occurrence, or ``None`` when
                the template is deleted, its project is inactive, the date is
                off-grid, excluded, cut off, ended, or already materialized.

        Notes:
            - ``now`` is accepted for parity with list projection and does not
              change the single-occurrence result.
            - Performs no writes and does not commit.
        """
        if series.deleted_at is not None:
            return None
        if series.project_id is not None and not await self._project_reader.project_is_active(
            user_id,
            series.project_id,
        ):
            return None
        rule = self._repeat_rule(series)
        if rule is None:
            return None
        try:
            if not is_occurrence(rule, series.starts_on, occurrence_on):
                return None
        except ValueError, OverflowError:
            return None
        if series.repeat_cutoff_on is not None and occurrence_on >= series.repeat_cutoff_on:
            return None
        if await self._series_repository.has_exclusion(user_id, series.id, occurrence_on):
            return None
        materialized = await self._task_repository.list_series_due_dates(
            user_id,
            series.id,
            occurrence_on,
            occurrence_on,
        )
        if occurrence_on in materialized:
            return None
        try:
            return await self._details.detail_virtual(user_id, series, occurrence_on)
        except ValueError, OverflowError, ZoneInfoNotFoundError:
            return None

    def _project_is_visible(
        self,
        series: TaskSeries,
        projects_by_id: dict[int, Project],
    ) -> bool:
        """
        Report whether a series belongs to a project that may project virtuals.

        Purpose:
            Apply the archived/deleted project gate before computing dates.

        Args:
            series: Series template under consideration.
            projects_by_id: Non-deleted projects loaded for the page.

        Returns:
            bool: ``True`` when the series has no project or its project is
                non-deleted and unarchived.

        Notes:
            - Deleted projects are absent from ``projects_by_id``.
            - Performs no writes and does not commit.
        """
        if series.project_id is None:
            return True
        project = projects_by_id.get(series.project_id)
        return project is not None and project.archived_at is None

    def _matches_query(self, series: TaskSeries, lowered_query: str) -> bool:
        """
        Check whether a series matches the text filter.

        Purpose:
            Keep virtual projection consistent with persisted title and
            description search.

        Args:
            series: Series template under consideration.
            lowered_query: Case-folded search text.

        Returns:
            bool: ``True`` when the title or description contains the query.

        Notes:
            - Performs no writes and does not commit.
        """
        return (
            lowered_query in series.title.lower()
            or lowered_query in (series.description or "").lower()
        )

    def _repeat_rule(self, series: TaskSeries) -> RepeatRule | None:
        """
        Recover a valid repeat rule from a template.

        Purpose:
            Reject persisted values that no longer map to a supported rule
            instead of failing the whole listing.

        Args:
            series: Series template with persisted repeat columns.

        Returns:
            RepeatRule | None: The repeat rule, or ``None`` when stored values
                are unsupported.

        Notes:
            - Performs no writes and does not commit.
        """
        try:
            return repeat_rule_from_series(series)
        except KeyError, ValueError:
            return None
