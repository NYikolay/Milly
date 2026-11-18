import type { ReactElement, ReactNode, Ref } from "react";

import bellIcon from "~/assets/icons/bell.svg?no-inline";
import calendarIcon from "~/assets/icons/calendar.svg?no-inline";
import flagIcon from "~/assets/icons/flag.svg?no-inline";
import repeatIcon from "~/assets/icons/repeat.svg?no-inline";
import tagPlusIcon from "~/assets/icons/tag-plus.svg";
import tagIcon from "~/assets/icons/tag.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";
import type { LabelResponse } from "~/lib/labels/types";
import { getProjectIcon, NO_PROJECT_ICON } from "~/lib/projects/project-icons";
import type { ProjectResponse } from "~/lib/projects/types";
import { formatAllDayChip, formatDueChip } from "~/lib/tasks/date-time";
import { priorityFlagColor, priorityShortLabel } from "~/lib/tasks/priority";
import type { Priority, TaskRepeat } from "~/lib/tasks/types";

import type { QuickAddStep } from "./quick-add-step";

export type QuickAddChipStep = QuickAddStep;

export type QuickAddChipRefs = Partial<
  Record<QuickAddChipStep, Ref<HTMLButtonElement>>
>;

export interface QuickAddChipsProps {
  labels: LabelResponse[];
  project?: ProjectResponse;
  now: Date;
  timeZone: string;
  selectedLabelIds: number[];
  priority: Priority;
  dueDate: string;
  dueTime: string;
  allDay: boolean;
  repeat: TaskRepeat | null;
  remindersEnabled: boolean;
  beforeDueEnabled: boolean;
  scheduledEnabled: boolean;
  onOpenStep: (step: QuickAddChipStep) => void;
  chipRefs?: QuickAddChipRefs;
}

interface QuickAddChipProps {
  ariaLabel: string;
  icon?: ReactNode;
  endIcon?: ReactNode;
  iconGap?: "tight" | "default";
  label: string;
  onOpen: () => void;
  buttonRef?: Ref<HTMLButtonElement>;
  className?: string;
  active?: boolean;
}

function QuickAddChip({
  ariaLabel,
  icon,
  endIcon,
  iconGap = "default",
  label,
  onOpen,
  buttonRef,
  className,
  active = false,
}: QuickAddChipProps): ReactElement {
  return (
    <button
      ref={buttonRef}
      aria-haspopup="dialog"
      aria-label={ariaLabel}
      className={cn(
        "inline-flex h-[30px] max-w-full shrink-0 items-center whitespace-nowrap rounded-[25px] border bg-app-card px-[10px] text-[13px] leading-[1.4] text-app-text-secondary transition-colors active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent",
        iconGap === "tight" ? "gap-[2px]" : "gap-[5px]",
        active ? "border-app-stroke-active" : "border-app-stroke",
        className,
      )}
      onClick={onOpen}
      type="button"
    >
      {icon}
      <span className="min-w-0 truncate">{label}</span>
      {endIcon}
    </button>
  );
}

export function QuickAddChips({
  labels,
  project,
  now,
  timeZone,
  selectedLabelIds,
  priority,
  dueDate,
  dueTime,
  allDay,
  repeat,
  remindersEnabled,
  beforeDueEnabled,
  scheduledEnabled,
  onOpenStep,
  chipRefs,
}: QuickAddChipsProps): ReactElement {
  const selectedLabels = selectedLabelIds
    .map((id) => labels.find((label) => label.id === id))
    .filter((label): label is LabelResponse => label !== undefined);
  const firstSelectedLabel = selectedLabels[0];
  const labelsText = firstSelectedLabel
    ? selectedLabels.length > 1
      ? `${firstSelectedLabel.name}... + ${selectedLabels.length - 1}`
      : firstSelectedLabel.name
    : "Без метки";
  const labelsIcon = firstSelectedLabel ? (
    <span
      className="inline-flex"
      style={{ color: firstSelectedLabel.color.hex }}
    >
      <AssetIcon className="size-[18px]" src={tagIcon} />
    </span>
  ) : (
    <AssetIcon className="size-[18px]" src={tagPlusIcon} />
  );

  return (
    <div className="flex flex-wrap gap-[5px]">
      <QuickAddChip
        ariaLabel="Дата и время задачи"
        buttonRef={chipRefs?.due}
        endIcon={
          repeat !== null ? (
            <AssetIcon className="size-[15px]" src={repeatIcon} />
          ) : null
        }
        icon={<AssetIcon className="size-[18px]" src={calendarIcon} />}
        iconGap="tight"
        label={
          allDay
            ? formatAllDayChip(dueDate, timeZone, now)
            : formatDueChip(dueDate, dueTime, timeZone, now)
        }
        onOpen={() => onOpenStep("due")}
      />
      <QuickAddChip
        active={remindersEnabled && (beforeDueEnabled || scheduledEnabled)}
        ariaLabel="Автонапоминания"
        buttonRef={chipRefs?.reminders}
        icon={<AssetIcon className="size-[18px]" src={bellIcon} />}
        label="Напоминание"
        onOpen={() => onOpenStep("reminders")}
      />
      <QuickAddChip
        ariaLabel="Приоритет задачи"
        buttonRef={chipRefs?.priority}
        className="font-semibold"
        icon={
          <span className={cn("inline-flex", priorityFlagColor(priority))}>
            <AssetIcon className="size-[18px]" src={flagIcon} />
          </span>
        }
        label={priorityShortLabel(priority)}
        onOpen={() => onOpenStep("priority")}
      />
      <QuickAddChip
        ariaLabel={project ? `Проект: ${project.name}` : "Выбрать проект"}
        buttonRef={chipRefs?.project}
        icon={
          <span
            className={
              project ? "inline-flex" : "inline-flex text-app-text-secondary"
            }
            style={project ? { color: project.color.hex } : undefined}
          >
            <AssetIcon
              className="size-[18px]"
              src={project ? getProjectIcon(project.icon) : NO_PROJECT_ICON}
            />
          </span>
        }
        label={project?.name ?? "Без проекта"}
        onOpen={() => onOpenStep("project")}
      />
      <QuickAddChip
        ariaLabel="Выбрать метки"
        buttonRef={chipRefs?.labels}
        icon={labelsIcon}
        label={labelsText}
        onOpen={() => onOpenStep("labels")}
      />
    </div>
  );
}
