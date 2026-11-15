import { useEffect, useState } from "react";
import type { ReactElement } from "react";

import {
  ScheduleStep,
  type ScheduleStepView,
} from "~/components/tasks/schedule/schedule-step";
import { BottomSheet } from "~/components/ui/bottom-sheet";
import type { LabelResponse } from "~/lib/labels/types";
import type { ProjectResponse } from "~/lib/projects/types";
import type { QuickTaskDraft } from "~/lib/tasks/quick-task-schema";
import type { ScheduleDraft } from "~/lib/tasks/schedule";
import { useTelegram } from "~/providers/telegram-provider";

import { LabelsStep } from "./labels-step";
import { PriorityStep } from "./priority-step";
import { getQuickAddHeader } from "./quick-add-step";
import type { QuickAddStep } from "./quick-add-step";
import { ProjectStep } from "./project-step";
import { RemindersStep } from "./reminders-step";

export interface QuickAddDetailSheetProps {
  step: QuickAddStep | null;
  values: QuickTaskDraft;
  amountInput: string;
  labels: LabelResponse[];
  isLabelsLoading: boolean;
  isLabelsError: boolean;
  onRetryLabels: () => void;
  projects: ProjectResponse[];
  isProjectsLoading: boolean;
  isProjectsError: boolean;
  onRetryProjects: () => void;
  now: Date;
  timeZone: string;
  onClose: () => void;
  onPatch: (patch: Partial<QuickTaskDraft>) => void;
  onAmountInputChange: (value: string) => void;
  onApply: (patch: Partial<QuickTaskDraft>) => void;
}

function toScheduleDraft(values: QuickTaskDraft): ScheduleDraft {
  return {
    dueDate: values.dueDate,
    dueTime: values.dueTime,
    allDay: values.allDay,
    repeat: values.repeat,
    deadlineEnabled: values.deadlineEnabled,
    deadlineDate: values.deadlineDate,
    deadlineTime: values.deadlineTime,
  };
}

function toQuickTaskPatch(
  patch: Partial<ScheduleDraft>,
): Partial<QuickTaskDraft> {
  const next: Partial<QuickTaskDraft> = {};

  if (patch.dueDate !== undefined) next.dueDate = patch.dueDate;
  if (patch.dueTime !== undefined) next.dueTime = patch.dueTime;
  if (patch.allDay !== undefined) next.allDay = patch.allDay;
  if (patch.repeat !== undefined) next.repeat = patch.repeat;
  if (patch.deadlineEnabled !== undefined) {
    next.deadlineEnabled = patch.deadlineEnabled;
  }
  if (patch.deadlineDate !== undefined) {
    next.deadlineDate = patch.deadlineDate;
  }
  if (patch.deadlineTime !== undefined) {
    next.deadlineTime = patch.deadlineTime;
  }

  return next;
}

function toQuickTaskScheduleFields(
  value: ScheduleDraft,
): Partial<QuickTaskDraft> {
  return {
    dueDate: value.dueDate,
    dueTime: value.dueTime,
    allDay: value.allDay,
    repeat: value.repeat,
    deadlineEnabled: value.deadlineEnabled,
    deadlineDate: value.deadlineDate,
    deadlineTime: value.deadlineTime,
  };
}

export function QuickAddDetailSheet({
  step,
  values,
  amountInput,
  labels,
  isLabelsLoading,
  isLabelsError,
  onRetryLabels,
  projects,
  isProjectsLoading,
  isProjectsError,
  onRetryProjects,
  now,
  timeZone,
  onClose,
  onPatch,
  onAmountInputChange,
  onApply,
}: QuickAddDetailSheetProps): ReactElement {
  const { haptics } = useTelegram();
  const [scheduleStep, setScheduleStep] =
    useState<ScheduleStepView>("date");
  const isRepeatStep = step === "due" && scheduleStep === "repeat";

  useEffect(() => {
    if (step !== "due") {
      setScheduleStep("date");
    }
  }, [step]);

  return (
    <BottomSheet
      bodyClassName="px-[15px] pt-[15px]"
      expanded
      onBack={isRepeatStep ? () => setScheduleStep("date") : undefined}
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
      open={step !== null}
      panelAnimateLayout
      showCloseButton
      swipeToClose
      title={
        isRepeatStep
          ? "Повтор задачи"
          : step
            ? getQuickAddHeader(step).title
            : ""
      }
    >
      {step === "labels" ? (
        <LabelsStep
          isError={isLabelsError}
          isLoading={isLabelsLoading}
          labels={labels}
          onChange={(ids) => onPatch({ labelIds: ids })}
          onApply={(ids) => onApply({ labelIds: ids })}
          onRetry={onRetryLabels}
          selectedIds={values.labelIds}
        />
      ) : null}
      {step === "project" ? (
        <ProjectStep
          isError={isProjectsError}
          isLoading={isProjectsLoading}
          onChange={(projectId) => onPatch({ projectId })}
          onApply={(projectId) => onApply({ projectId })}
          onRetry={onRetryProjects}
          projects={projects}
          selectedId={values.projectId}
        />
      ) : null}
      {step === "priority" ? (
        <PriorityStep
          onChange={(priority) => onPatch({ priority })}
          onApply={(priority) => onApply({ priority })}
          value={values.priority}
        />
      ) : null}
      {step === "due" ? (
        <ScheduleStep
          allowDeadline
          now={now}
          onChange={(patch) => onPatch(toQuickTaskPatch(patch))}
          onApply={(next) => onApply(toQuickTaskScheduleFields(next))}
          onStepChange={setScheduleStep}
          onToggleHaptic={() => haptics.selection()}
          step={scheduleStep}
          timeZone={timeZone}
          value={toScheduleDraft(values)}
        />
      ) : null}
      {step === "reminders" ? (
        <RemindersStep
          amountInput={amountInput}
          onChange={(patch) => onPatch(patch)}
          onAmountInputChange={onAmountInputChange}
          onApply={(next) => onApply(next)}
          onToggleHaptic={() => haptics.selection()}
          value={{
            remindersEnabled: values.remindersEnabled,
            beforeDueEnabled: values.beforeDueEnabled,
            beforeDueAmount: values.beforeDueAmount,
            beforeDueUnit: values.beforeDueUnit,
            scheduledEnabled: values.scheduledEnabled,
            scheduledIntervalDays: values.scheduledIntervalDays,
            scheduledTime: values.scheduledTime,
          }}
        />
      ) : null}
    </BottomSheet>
  );
}
