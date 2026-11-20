import type { ReactElement, ReactNode } from "react";

import bellIcon from "~/assets/icons/bell.svg?no-inline";
import calendarIcon from "~/assets/icons/calendar.svg?no-inline";
import chevronRightIcon from "~/assets/icons/chevron-right.svg?no-inline";
import deadlineIcon from "~/assets/icons/deadline.svg?no-inline";
import editIcon from "~/assets/icons/edit.svg?no-inline";
import flagIcon from "~/assets/icons/flag.svg?no-inline";
import folderIcon from "~/assets/icons/folder.svg?no-inline";
import repeatIcon from "~/assets/icons/repeat.svg?no-inline";
import tagRawIcon from "~/assets/icons/tag-raw.svg?no-inline";

import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import type { LabelResponse } from "~/lib/labels/types";
import type { ProjectResponse } from "~/lib/projects/types";
import { priorityFlagColor } from "~/lib/tasks/priority";
import {
  findTaskLabelColor,
  formatTaskDeadlineValue,
  formatTaskDueValue,
  formatTaskLabelsSummary,
  formatTaskPriority,
  formatTaskReminderSummary,
  formatTaskRepeatSummary,
} from "~/lib/tasks/task-detail";
import { isTaskOverdue } from "~/lib/tasks/task-overdue";
import type { TaskResponse } from "~/lib/tasks/types";

export interface TaskDetailCardProps {
  task: TaskResponse;
  project?: ProjectResponse;
  labels: readonly LabelResponse[];
  timeZone: string;
  now: Date;
  isDueDateWarning?: boolean;
  onEditClick?: () => void;
  onDueClick?: () => void;
  onLabelsClick?: () => void;
  onPriorityClick?: () => void;
  onProjectClick?: () => void;
  onReminderClick?: () => void;
}

interface DetailRowProps {
  iconSrc: string;
  iconClassName?: string;
  label: string;
  value: ReactNode;
  valueClassName?: string;
  gapClassName?: string;
  isLast: boolean;
  onClick?: () => void;
  ariaLabel?: string;
}

function DetailRow({
  iconSrc,
  iconClassName,
  label,
  value,
  valueClassName,
  gapClassName,
  isLast,
  onClick,
  ariaLabel,
}: DetailRowProps): ReactElement {
  const className = cn(
    "flex h-[51px] items-center",
    gapClassName ?? "gap-[10px]",
    !isLast && "border-b border-app-stroke",
    onClick &&
      "w-full text-left focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent",
  );

  const content = (
    <>
      <span className="flex shrink-0 items-center gap-[10px]">
        <AssetIcon
          className={cn(
            "shrink-0",
            iconClassName ?? "size-[20px] text-app-text",
          )}
          src={iconSrc}
        />
        <span className="text-[16px] leading-[1.3] text-app-text">
          {label}
        </span>
      </span>
      <span
        className={cn(
          "flex min-w-0 flex-1 items-center justify-end gap-[5px] text-right text-[13px] leading-[1.4]",
          valueClassName,
        )}
      >
        {typeof value === "string" ? (
          <span className="min-w-0 truncate">{value}</span>
        ) : (
          value
        )}
      </span>
      {onClick ? (
        <AssetIcon
          className="size-[18px] shrink-0 text-app-text-secondary"
          src={chevronRightIcon}
        />
      ) : null}
    </>
  );

  if (onClick) {
    return (
      <button
        aria-label={ariaLabel}
        className={className}
        onClick={onClick}
        type="button"
      >
        {content}
      </button>
    );
  }

  return <div className={className}>{content}</div>;
}

export function TaskDetailCard({
  task,
  project,
  labels,
  timeZone,
  now,
  isDueDateWarning = false,
  onEditClick,
  onDueClick,
  onLabelsClick,
  onPriorityClick,
  onProjectClick,
  onReminderClick,
}: TaskDetailCardProps): ReactElement {
  const overdue = isTaskOverdue(task, now);
  const labelsSummary = formatTaskLabelsSummary(task.labels);
  const labelColor =
    findTaskLabelColor(task.labels, labels) ?? "var(--app-success)";
  const labelsValue =
    task.labels.length > 0 ? (
      <>
        <span className="shrink-0" style={{ color: labelColor }}>
          <AssetIcon className="size-[18px]" src={tagRawIcon} />
        </span>
        <span className="min-w-0 truncate text-app-text">{labelsSummary}</span>
      </>
    ) : (
      <span className="text-app-text-secondary">{labelsSummary}</span>
    );

  return (
    <div className="flex flex-col rounded-[28px] bg-app-card px-[15px] py-[15px]">
      <DetailRow
        ariaLabel="Изменить срок"
        iconSrc={calendarIcon}
        isLast={false}
        label="Срок"
        onClick={onDueClick}
        value={formatTaskDueValue(task, timeZone, now)}
        valueClassName={
          isDueDateWarning || overdue
            ? "text-app-destructive"
            : "text-app-accent"
        }
      />
      {task.repeat != null ? (
        <DetailRow
          iconSrc={repeatIcon}
          isLast={false}
          label="Повтор"
          value={formatTaskRepeatSummary(task.repeat)}
          valueClassName="text-app-text-secondary"
        />
      ) : null}
      {task.deadline_at != null ? (
        <DetailRow
          iconSrc={deadlineIcon}
          isLast={false}
          label="Дедлайн"
          value={formatTaskDeadlineValue(task.deadline_at, timeZone, now)}
          valueClassName="text-app-text-secondary"
        />
      ) : null}
      <DetailRow
        ariaLabel="Изменить напоминание"
        iconSrc={bellIcon}
        isLast={false}
        label="Напоминание"
        onClick={onReminderClick}
        value={formatTaskReminderSummary(task)}
        valueClassName="text-app-text-secondary"
      />
      <DetailRow
        ariaLabel="Изменить приоритет"
        iconClassName={cn("size-[18px]", priorityFlagColor(task.priority))}
        iconSrc={flagIcon}
        isLast={false}
        label="Приоритет"
        onClick={onPriorityClick}
        value={formatTaskPriority(task.priority)}
        valueClassName="text-app-text-secondary"
      />
      <DetailRow
        ariaLabel="Изменить метки"
        gapClassName="gap-[11px]"
        iconSrc={tagRawIcon}
        isLast={false}
        label="Метки"
        onClick={onLabelsClick}
        value={labelsValue}
      />
      <DetailRow
        ariaLabel="Изменить проект"
        gapClassName="gap-[11px]"
        iconSrc={folderIcon}
        isLast={onEditClick === undefined}
        label="Проект"
        onClick={onProjectClick}
        value={project?.name ?? "Без проекта"}
        valueClassName="text-app-text-secondary"
      />
      {onEditClick ? (
        <button
          aria-label="Изменить название и описание задачи"
          className="flex h-[51px] w-full items-center gap-[5px] text-left text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent active:opacity-70"
          onClick={onEditClick}
          type="button"
        >
          <AssetIcon className="size-[20px] shrink-0" src={editIcon} />
          <span className="text-[16px] leading-[1.3]">
            Изменить название и описание задачи
          </span>
        </button>
      ) : null}
    </div>
  );
}
