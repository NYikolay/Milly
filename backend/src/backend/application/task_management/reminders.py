"""Reminder delivery orchestration and instance reminder slot building."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from time import monotonic as _monotonic_clock
from zoneinfo import ZoneInfo

import structlog

from backend.application.ports.collaborators import (
    ProjectReader,
    ReminderSender,
    SeriesReader,
    TaskReader,
)
from backend.application.ports.task_management import (
    AccountRepository,
    PaletteRepository,
    ReminderRepository,
)
from backend.application.ports.unit_of_work import UnitOfWork
from backend.application.task_management.reminder_presenter import (
    build_reminder_widget_state,
    render_reminder_text,
    render_reminder_widget_html,
    supports_widget,
)
from backend.domain.entities import Label, ReminderDelivery, TaskReminder
from backend.domain.enums import DeliveryStatus, ReminderKind
from backend.domain.task_management.models import (
    ReminderContent,
    ReminderInput,
    ReminderLabel,
    RepeatRule,
)
from backend.domain.task_management.policies import (
    before_due_time,
    build_task_reminder,
    first_scheduled_time,
    localize_wall_time,
    next_reminder_slot,
    rebuild_reminder_slot,
)
from backend.domain.task_management.recurrence import (
    is_occurrence,
    occurrence_on_or_after,
)

_MAX_ATTEMPTS = 5
_LOCK_LEASE = timedelta(minutes=5)
_BACKOFF_BASE = timedelta(seconds=60)
_MISSING_TELEGRAM = "Telegram profile is missing"
_DISPATCH_BATCH_SIZE = 100
_DISPATCH_TIMEOUT_SECONDS = 240.0

logger = structlog.get_logger(__name__)

__all__ = ["ReminderDispatcher", "build_instance_reminder"]


def build_instance_reminder(
    template: TaskReminder,
    *,
    task_id: int,
    due_at: datetime,
    occurrence_on: date,
    timezone: str,
    repeat_rule: RepeatRule,
    starts_on: date,
    all_day: bool,
    now: datetime,
) -> TaskReminder | None:
    """
    Build one single-shot reminder for a materialized series occurrence.

    Purpose:
        Compute the first deliverable slot from the occurrence schedule while
        keeping every instance reminder single-shot and using the task
        timezone for scheduled wall time.

    Args:
        template: Series template reminder.
        task_id: Materialized occurrence identifier.
        due_at: Absolute occurrence due instant; end-of-day for all-day tasks.
        occurrence_on: Original occurrence date on the series grid.
        timezone: Task IANA timezone used for scheduled wall time.
        repeat_rule: Recurrence rule used to move off-grid scheduled slots.
        starts_on: Series anchor date.
        all_day: Whether the occurrence occupies the whole local day.
        now: Current instant used as the lower bound and to drop past slots.

    Returns:
        TaskReminder | None: An armed single-shot reminder, or ``None`` when
            the rule kind is unsupported, the slot is already past, or the
            schedule overflows the supported range.

    Notes:
        - Before-due slots anchor at ``due_at`` for timed occurrences and at
          the local start of day for all-day occurrences.
        - A scheduled slot that lands on a non-occurrence date moves to the
          next grid occurrence while keeping its wall time.
        - The returned reminder has ``single_shot=True`` and the task timezone;
          it does not persist anything.
    """
    zone = ZoneInfo(timezone)
    anchor = localize_wall_time(occurrence_on, time.min, zone) if all_day else due_at
    if template.kind == ReminderKind.BEFORE_DUE.value:
        try:
            slot = before_due_time(
                due_at=anchor,
                offset_minutes=template.offset_minutes or 0,
            )
        except OverflowError:
            return None
        if slot <= now:
            return None
        return _instance_reminder_row(
            template,
            task_id=task_id,
            timezone=timezone,
            next_run_at=slot,
        )
    if template.kind != ReminderKind.SCHEDULED.value:
        return None
    wall_time = template.time_of_day or time(0, 0)
    try:
        slot = first_scheduled_time(
            due_at=anchor,
            time_of_day=wall_time,
            timezone=zone,
            interval_days=template.interval_days or 1,
            now=now,
        )
        slot_date = slot.astimezone(zone).date()
        if not is_occurrence(repeat_rule, starts_on, slot_date):
            next_on = occurrence_on_or_after(repeat_rule, starts_on, slot_date)
            if next_on is None:
                return None
            slot = localize_wall_time(next_on, wall_time, zone)
    except ValueError, OverflowError:
        return None
    if slot <= now:
        return None
    return _instance_reminder_row(
        template,
        task_id=task_id,
        timezone=timezone,
        next_run_at=slot,
    )


def reminder_anchor(due_at: datetime, *, all_day: bool, timezone: str) -> datetime:
    """
    Resolve the reminder anchor for a task due instant.

    Purpose:
        Use ``due_at`` for timed tasks and the start of the local due day for
        all-day tasks, so before-due and scheduled rebuilds do not collapse to
        the end-of-day due instant.

    Args:
        due_at: Absolute task due instant; end-of-day for all-day tasks.
        all_day: Whether the task occupies the whole local day.
        timezone: Task IANA timezone used for the all-day local date.

    Returns:
        datetime: The aware anchor instant.

    Notes:
        - Performs no writes.
    """
    if not all_day:
        return due_at
    zone = ZoneInfo(timezone)
    return localize_wall_time(due_at.astimezone(zone).date(), time.min, zone)


def build_rebuilt_task_reminder(
    reminder: ReminderInput,
    *,
    user_id: int,
    task_id: int,
    due_at: datetime,
    timezone: str,
    all_day: bool,
    now: datetime,
) -> TaskReminder | None:
    """
    Build a task reminder from a rule using the all-day-aware anchor.

    Purpose:
        Share rebuild semantics between ``This task``, ``All tasks``, and
        conversion paths so all-day before-due and scheduled slots anchor at
        local start of day.

    Args:
        reminder: Validated reminder rule.
        user_id: Owner identifier.
        task_id: Task identifier.
        due_at: Absolute task due instant; end-of-day for all-day tasks.
        timezone: Task IANA timezone.
        all_day: Whether the task occupies the whole local day.
        now: Current instant used as the slot lower bound.

    Returns:
        TaskReminder | None: The reminder row, or ``None`` when a before-due
            moment has passed.

    Raises:
        ReminderConfigurationError: If the reminder schedule overflows the
            datetime range.

    Notes:
        - Delegates to the domain builder with the all-day anchor.
        - Does not persist or arm delivered single-shot rules; callers own that
          policy.
    """
    return build_task_reminder(
        reminder,
        user_id=user_id,
        task_id=task_id,
        due_at=reminder_anchor(due_at, all_day=all_day, timezone=timezone),
        timezone_name=timezone,
        now=now,
    )


def rebuild_task_reminder_slot(
    reminder: TaskReminder,
    *,
    due_at: datetime,
    timezone: str,
    all_day: bool,
    now: datetime,
) -> datetime | None:
    """
    Recompute one persisted task reminder slot with the all-day-aware anchor.

    Purpose:
        Keep resume, uncomplete, and existing-rule rebuilds aligned with
        materialization for all-day before-due and scheduled reminders.

    Args:
        reminder: Persisted task reminder to rebuild.
        due_at: Absolute task due instant; end-of-day for all-day tasks.
        timezone: Task IANA timezone.
        all_day: Whether the task occupies the whole local day.
        now: Current instant used as the lower bound.

    Returns:
        datetime | None: The next deliverable slot, or ``None`` when a
            before-due moment has passed.

    Raises:
        ReminderConfigurationError: If the reminder schedule overflows the
            datetime range.

    Notes:
        - Does not persist; the caller owns the slot write.
    """
    return rebuild_reminder_slot(
        reminder,
        due_at=reminder_anchor(due_at, all_day=all_day, timezone=timezone),
        now=now,
    )


def _instance_reminder_row(
    template: TaskReminder,
    *,
    task_id: int,
    timezone: str,
    next_run_at: datetime | None,
) -> TaskReminder:
    """
    Copy a template rule into one single-shot instance reminder row.

    Purpose:
        Reuse the template kind, parameters, and enabled state while replacing
        ownership, timezone, and the computed slot.

    Args:
        template: Series template reminder.
        task_id: Materialized occurrence identifier.
        timezone: Task IANA timezone stored on the instance rule.
        next_run_at: Armed slot, or ``None`` for an inactive rule.

    Returns:
        TaskReminder: The transient instance reminder.

    Notes:
        - The row is single-shot so the dispatcher never advances it.
        - Performs no persistence.
    """
    return TaskReminder(
        user_id=template.user_id,
        task_id=task_id,
        kind=template.kind,
        enabled=template.enabled,
        single_shot=True,
        offset_minutes=template.offset_minutes,
        interval_days=template.interval_days,
        time_of_day=template.time_of_day,
        timezone=timezone,
        next_run_at=next_run_at,
    )


class ReminderDispatcher:
    """Delivers due reminder messages and tracks idempotent delivery rows."""

    def __init__(
        self,
        reminder_repository: ReminderRepository,
        task_reader: TaskReader,
        series_reader: SeriesReader,
        project_reader: ProjectReader,
        palette_repository: PaletteRepository,
        account_repository: AccountRepository,
        unit_of_work: UnitOfWork,
        sender: ReminderSender,
        clock: Callable[[], datetime] | None = None,
        monotonic: Callable[[], float] | None = None,
    ) -> None:
        """
        Initialize the dispatcher with persistence, transport, and time ports.

        Purpose:
            Keep delivery orchestration independent of Taskiq and Telegram
            while allowing deterministic clocks in tests.

        Args:
            reminder_repository: Persistence operations for reminders and
                deliveries.
            task_reader: Task and task-label lookups used to recheck delivery
                eligibility.
            series_reader: Series and series-label lookups used to recheck
                reminder content.
            project_reader: Project activity and display-data lookups.
            palette_repository: Palette lookups for project and label colors.
            account_repository: Telegram chat lookup for the reminder owner.
            unit_of_work: Transaction boundary for claims, delivery outcomes,
                and slot updates.
            sender: Telegram-like message sender.
            clock: Current-time provider. Defaults to the current UTC time.
            monotonic: Monotonic time provider used for the dispatch deadline.
                Defaults to ``time.monotonic``.

        Notes:
            - Repositories flush only; every explicit commit and rollback goes
              through ``unit_of_work``.
        """
        self._reminder_repository = reminder_repository
        self._task_reader = task_reader
        self._series_reader = series_reader
        self._project_reader = project_reader
        self._palette_repository = palette_repository
        self._account_repository = account_repository
        self._unit_of_work = unit_of_work
        self._sender = sender
        self._clock = clock if clock is not None else lambda: datetime.now(UTC)
        self._monotonic = monotonic if monotonic is not None else _monotonic_clock

    async def dispatch_due(self) -> int:
        """
        Deliver one bounded batch of due reminders and return the send count.

        Purpose:
            Run the periodic reminder-delivery job without duplicate sends or
            unbounded runtime.

        Returns:
            int: Number of deliveries successfully sent in this run.

        Notes:
            - At most ``_DISPATCH_BATCH_SIZE`` due reminders are listed per run.
            - The deadline is checked before each candidate; an in-flight send
              always completes and remaining due reminders stay for the next
              run once ``_DISPATCH_TIMEOUT_SECONDS`` has elapsed.
            - Already sent ``(reminder_id, scheduled_for)`` keys are skipped.
            - Cancelled deliveries for a current slot are reactivated.
            - Messages are sent as the packaged HTML widget with the project
              icon inlined, encoded state, and no caption when the owner's
              client reports Bot API 9.6 or newer; older, missing, or invalid
              versions receive an HTML text reminder instead.
            - Each claimed reminder is rechecked for an active master toggle,
              non-deleted owner, and active project before sending.
            - A missing Telegram profile fails the delivery without sending.
            - Retryable failures stay pending with exponential backoff; the
              fifth failed attempt marks the delivery failed.
            - Before-due and single-shot reminders clear ``next_run_at`` after
              a successful or final failed delivery; recurring scheduled
              reminders advance to their next interval.
            - The next slot is computed before sending; a successful send is
              committed before the slot update so a later slot failure cannot
              cause a second message.
            - Every delivery outcome commits so earlier work survives a later
              failure; unexpected errors roll back and continue with the next
              reminder without touching stale entities.
            - Each failed delivery attempt emits one safe
              ``task.reminder_delivery_failed`` event with identifiers and
              diagnostics but no message content; successful sends are not
              logged individually.
            - Every completed run after candidates are loaded ends with a
              ``task.reminder_dispatch_summary`` event carrying outcome
              counters, the candidate count, the processed count, deadline and
              batch flags, and the run duration; a failure while listing due
              reminders aborts before the summary.
        """
        now = self._clock()
        started = self._monotonic()
        sent = 0
        failed_final = 0
        retry_scheduled = 0
        cancelled = 0
        skipped = 0
        errors = 0
        processed = 0
        timed_out = False
        candidates = [
            (reminder.id, reminder.user_id)
            for reminder in await self._reminder_repository.list_due_reminders(
                now,
                limit=_DISPATCH_BATCH_SIZE,
            )
        ]
        for reminder_id, _user_id in candidates:
            if self._monotonic() - started >= _DISPATCH_TIMEOUT_SECONDS:
                timed_out = True
                break
            processed += 1
            try:
                reminder = await self._reminder_repository.claim_due_reminder(reminder_id, now)
                if reminder is None or reminder.next_run_at is None:
                    skipped += 1
                    await self._unit_of_work.commit()
                    continue

                scheduled_for = reminder.next_run_at
                delivery = await self._reminder_repository.get_delivery(
                    reminder.id,
                    scheduled_for,
                )
                if delivery is not None and delivery.status == DeliveryStatus.SENT.value:
                    skipped += 1
                    await self._reminder_repository.update_reminder_next_run_at(
                        reminder,
                        next_reminder_slot(reminder, current=scheduled_for, now=now),
                    )
                    await self._unit_of_work.commit()
                    continue

                content = await self._dispatchable_content(reminder)
                if content is None:
                    cancelled += 1
                    if delivery is None:
                        delivery = await self._reminder_repository.add_delivery(
                            _new_delivery(
                                reminder=reminder,
                                scheduled_for=scheduled_for,
                            )
                        )
                    if delivery.status != DeliveryStatus.CANCELLED.value:
                        await self._reminder_repository.cancel_delivery(delivery)
                    await self._reminder_repository.update_reminder_next_run_at(reminder, None)
                    await self._unit_of_work.commit()
                    continue

                if delivery is not None and delivery.status == DeliveryStatus.CANCELLED.value:
                    await self._reminder_repository.reactivate_delivery(delivery)
                if delivery is None:
                    delivery = await self._reminder_repository.add_delivery(
                        _new_delivery(
                            reminder=reminder,
                            scheduled_for=scheduled_for,
                        )
                    )
                if (
                    delivery.status == DeliveryStatus.SENDING.value
                    and delivery.locked_at is not None
                    and now - delivery.locked_at < _LOCK_LEASE
                ):
                    skipped += 1
                    await self._unit_of_work.commit()
                    continue
                if (
                    delivery.status == DeliveryStatus.PENDING.value
                    and delivery.next_attempt_at is not None
                    and delivery.next_attempt_at > now
                ):
                    skipped += 1
                    await self._unit_of_work.commit()
                    continue
                if (
                    delivery.status == DeliveryStatus.FAILED.value
                    and delivery.next_attempt_at is None
                ):
                    skipped += 1
                    await self._reminder_repository.update_reminder_next_run_at(
                        reminder,
                        next_reminder_slot(reminder, current=scheduled_for, now=now),
                    )
                    await self._unit_of_work.commit()
                    continue

                next_slot = next_reminder_slot(reminder, current=scheduled_for, now=now)
                await self._reminder_repository.mark_delivery_sending(delivery, now)
                await self._unit_of_work.commit()
                chat_id = await self._account_repository.get_telegram_id(reminder.user_id)
                if chat_id is None:
                    await self._reminder_repository.mark_delivery_failed(
                        delivery,
                        None,
                        _MISSING_TELEGRAM,
                    )
                    await self._reminder_repository.update_reminder_next_run_at(
                        reminder,
                        next_slot,
                    )
                    self._log_delivery_failure(
                        reminder,
                        scheduled_for=scheduled_for,
                        attempts=delivery.attempts,
                        final=True,
                        reason="telegram_profile_missing",
                    )
                    failed_final += 1
                    await self._unit_of_work.commit()
                    continue
                bot_api_version = await self._account_repository.get_bot_api_version(
                    reminder.user_id
                )
                kind = ReminderKind(reminder.kind)
                try:
                    if supports_widget(bot_api_version):
                        message_id = await self._sender.send_widget(
                            chat_id,
                            html=render_reminder_widget_html(content.project_icon),
                            chat_data=build_reminder_widget_state(
                                content,
                                kind=kind,
                                offset_minutes=reminder.offset_minutes,
                                now=now,
                                timezone_name=reminder.timezone,
                            ),
                        )
                    else:
                        message_id = await self._sender.send_text(
                            chat_id,
                            text=render_reminder_text(
                                content,
                                kind=kind,
                                offset_minutes=reminder.offset_minutes,
                                now=now,
                                timezone_name=reminder.timezone,
                            ),
                        )
                except Exception as error:
                    final = await self._record_failure(
                        reminder,
                        delivery,
                        scheduled_for=scheduled_for,
                        error=error,
                        now=now,
                    )
                    if final:
                        failed_final += 1
                    else:
                        retry_scheduled += 1
                    await self._unit_of_work.commit()
                    continue

                await self._reminder_repository.mark_delivery_sent(delivery, now, message_id)
                await self._unit_of_work.commit()
                await self._reminder_repository.update_reminder_next_run_at(reminder, next_slot)
                await self._unit_of_work.commit()
                sent += 1
            except Exception as error:
                errors += 1
                await self._unit_of_work.rollback()
                logger.warning(
                    "task.reminder_dispatch_failed",
                    reminder_id=reminder_id,
                    error=type(error).__name__,
                    error_type=type(error).__name__,
                    exc_info=True,
                )
        duration_ms = round((self._monotonic() - started) * 1000, 2)
        batch_full = len(candidates) >= _DISPATCH_BATCH_SIZE
        summary = {
            "sent": sent,
            "failed_final": failed_final,
            "retry_scheduled": retry_scheduled,
            "cancelled": cancelled,
            "skipped": skipped,
            "errors": errors,
            "due_count": len(candidates),
            "processed": processed,
            "timed_out": timed_out,
            "batch_full": batch_full,
            "duration_ms": duration_ms,
        }
        summary_log = (
            logger.warning if failed_final or errors or timed_out or batch_full else logger.info
        )
        summary_log("task.reminder_dispatch_summary", **summary)
        return sent

    async def _dispatchable_content(self, reminder: TaskReminder) -> ReminderContent | None:
        """
        Resolve the owner data when a claimed reminder may still be delivered.

        Purpose:
            Recheck the task or series, the parent series toggle, and the
            project after the row lock so a concurrent completion, toggle,
            archive, or deletion cannot send a stale reminder, then collect the
            title, priority, due time, labels, and project display data used to
            render the widget.

        Args:
            reminder: Reminder claimed for delivery.

        Returns:
            ReminderContent | None: Resolved owner data, or ``None`` when
                delivery must be cancelled.

        Notes:
            - The project display data and labels are loaded only after the
              active check passes.
            - Series content carries no due instant because template reminders
              have no schedule of their own.
        """
        if reminder.task_id is not None:
            task = await self._task_reader.get_task(reminder.user_id, reminder.task_id)
            if task is None or task.completed_at is not None or not task.reminders_enabled:
                return None
            if task.project_id is not None and not await self._project_reader.project_is_active(
                reminder.user_id,
                task.project_id,
            ):
                return None
            if task.series_id is not None:
                series = await self._series_reader.get_series(
                    reminder.user_id,
                    task.series_id,
                )
                if series is None or not series.reminders_enabled:
                    return None
            project_name, project_color, project_icon = await self._project_display(
                reminder.user_id,
                task.project_id,
            )
            labels = await self._task_reader.list_task_labels(
                reminder.user_id,
                task.id,
            )
            return ReminderContent(
                title=task.title,
                due_at=task.due_at,
                project_name=project_name,
                project_color=project_color,
                project_icon=project_icon,
                priority=task.priority,
                labels=await self._resolved_labels(labels),
            )
        if reminder.series_id is not None:
            series = await self._series_reader.get_series(
                reminder.user_id,
                reminder.series_id,
            )
            if series is None or not series.reminders_enabled:
                return None
            if series.project_id is not None and not await self._project_reader.project_is_active(
                reminder.user_id,
                series.project_id,
            ):
                return None
            project_name, project_color, project_icon = await self._project_display(
                reminder.user_id,
                series.project_id,
            )
            labels = await self._series_reader.list_series_labels(
                reminder.user_id,
                series.id,
            )
            return ReminderContent(
                title=series.title,
                due_at=None,
                project_name=project_name,
                project_color=project_color,
                project_icon=project_icon,
                priority=series.priority,
                labels=await self._resolved_labels(labels),
            )
        return None

    async def _project_display(
        self,
        user_id: int,
        project_id: int | None,
    ) -> tuple[str | None, str | None, str | None]:
        """
        Load the project display data used in a reminder widget.

        Purpose:
            Show the project, its palette color, and its icon key without
            failing delivery when the project disappeared between the active
            check and this read.

        Args:
            user_id: Owner identifier.
            project_id: Project reference from the task or series, when set.

        Returns:
            tuple[str | None, str | None, str | None]: The project name, palette
                color hex, and icon key, or ``(None, None, None)`` for reminders
                without a project or with a missing row.

        Notes:
            - A missing palette entry leaves the color unset so the widget falls
              back to its default accent.
            - Performs no writes and does not commit.
        """
        if project_id is None:
            return None, None, None
        project = await self._project_reader.get_project(user_id, project_id)
        if project is None:
            return None, None, None
        color = await self._palette_repository.get_palette_color(project.color_id)
        return project.name, color.hex if color is not None else None, project.icon

    async def _resolved_labels(self, labels: Sequence[Label]) -> tuple[ReminderLabel, ...]:
        """
        Resolve label palette colors for the reminder widget.

        Purpose:
            Turn assigned labels into widget display data with one palette
            lookup instead of one query per label.

        Args:
            labels: Non-deleted labels assigned to the task or series.

        Returns:
            tuple[ReminderLabel, ...]: Label names with their palette color hex;
                a missing palette entry leaves the color unset.

        Notes:
            - Returns immediately without a palette query for empty input.
            - Performs no writes and does not commit.
        """
        if not labels:
            return ()
        color_ids = tuple(sorted({label.color_id for label in labels}))
        colors = await self._palette_repository.get_palette_colors_by_ids(color_ids)
        return tuple(
            ReminderLabel(
                name=label.name,
                color=colors[label.color_id].hex if label.color_id in colors else None,
            )
            for label in labels
        )

    async def _record_failure(
        self,
        reminder: TaskReminder,
        delivery: ReminderDelivery,
        *,
        scheduled_for: datetime,
        error: Exception,
        now: datetime,
    ) -> bool:
        """
        Record a sender failure with backoff or final failure.

        Purpose:
            Apply the retry policy after Telegram rejects or fails a send and
            emit one safe delivery-failure event for the attempt.

        Args:
            reminder: Reminder whose slot was being delivered.
            delivery: Delivery row being attempted.
            scheduled_for: Slot that failed.
            error: Raised sender exception.
            now: Current instant used for backoff and slot advancement.

        Returns:
            bool: ``True`` when the attempt was final, ``False`` when a retry
                was scheduled.

        Notes:
            - Retryable failures keep the current reminder slot so the next
              run can retry after ``next_attempt_at``.
            - Final failures advance recurring scheduled slots and clear
              before-due and single-shot slots.
            - The changes stay in the current unit of work; the caller commits.
        """
        attempts = delivery.attempts
        error_name = type(error).__name__
        if attempts >= _MAX_ATTEMPTS:
            await self._reminder_repository.mark_delivery_failed(delivery, None, error_name)
            await self._reminder_repository.update_reminder_next_run_at(
                reminder,
                next_reminder_slot(reminder, current=scheduled_for, now=now),
            )
            self._log_delivery_failure(
                reminder,
                scheduled_for=scheduled_for,
                attempts=attempts,
                final=True,
                error=error,
            )
            return True
        next_attempt_at = now + _BACKOFF_BASE * (2 ** (attempts - 1))
        await self._reminder_repository.mark_delivery_pending(
            delivery,
            next_attempt_at,
            error_name,
        )
        self._log_delivery_failure(
            reminder,
            scheduled_for=scheduled_for,
            attempts=attempts,
            final=False,
            error=error,
            next_attempt_at=next_attempt_at,
        )
        return False

    def _log_delivery_failure(
        self,
        reminder: TaskReminder,
        *,
        scheduled_for: datetime,
        attempts: int,
        final: bool,
        error: Exception | None = None,
        reason: str | None = None,
        next_attempt_at: datetime | None = None,
    ) -> None:
        """
        Emit one safe delivery-failure event.

        Purpose:
            Record identifiers and safe diagnostics for a failed delivery
            attempt without exposing the message content.

        Args:
            reminder: Reminder whose slot failed.
            scheduled_for: Slot that failed.
            attempts: Attempt number recorded on the delivery.
            final: Whether this attempt was final.
            error: Sender exception, when the failure came from the sender.
            reason: Closed reason code for failures without a sender exception.
            next_attempt_at: Scheduled retry instant for a non-final sender
                failure.

        Returns:
            None: This method only emits a log event.

        Notes:
            - No message content, tokens, widget HTML, or chat data are logged.
        """
        fields: dict[str, object] = {
            "reminder_id": reminder.id,
            "user_id": reminder.user_id,
            "task_id": reminder.task_id,
            "series_id": reminder.series_id,
            "scheduled_for": scheduled_for.isoformat(),
            "attempts": attempts,
            "final": final,
        }
        if reason is not None:
            fields["reason"] = reason
        if error is not None:
            fields["error_type"] = type(error).__name__
            fields["http_status"] = getattr(error, "http_status", None)
            fields["telegram_error_code"] = getattr(error, "telegram_error_code", None)
        if next_attempt_at is not None:
            fields["next_attempt_at"] = next_attempt_at.isoformat()
        log = logger.error if final else logger.warning
        log("task.reminder_delivery_failed", **fields)


def _new_delivery(
    *,
    reminder: TaskReminder,
    scheduled_for: datetime,
) -> ReminderDelivery:
    """
    Build a pending delivery row for a reminder slot.

    Purpose:
        Create the idempotent delivery record before claiming it.

    Args:
        reminder: Reminder being delivered.
        scheduled_for: Slot being delivered.

    Returns:
        ReminderDelivery: A pending delivery row.
    """
    return ReminderDelivery(
        reminder_id=reminder.id,
        user_id=reminder.user_id,
        scheduled_for=scheduled_for,
        status=DeliveryStatus.PENDING.value,
        attempts=0,
    )
