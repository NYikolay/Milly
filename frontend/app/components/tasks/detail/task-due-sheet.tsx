import { useEffect, useState } from "react";
import type { ReactElement } from "react";

import {
  ScheduleStep,
  type ScheduleStepView,
} from "~/components/tasks/schedule/schedule-step";
import { BottomSheet } from "~/components/ui/bottom-sheet";
import { buildTaskDueUpdate, getTaskDueDraft } from "~/lib/tasks/task-due";
import type { ScheduleDraft } from "~/lib/tasks/schedule";
import type { TaskResponse, TaskUpdateInput } from "~/lib/tasks/types";

export interface TaskDueSheetProps {
  open: boolean;
  task: TaskResponse;
  timeZone: string;
  now: Date;
  isPending: boolean;
  error: string | null;
  onOpenChange: (open: boolean) => void;
  onSave: (input: TaskUpdateInput) => void;
  onToggleHaptic?: () => void;
}

export function TaskDueSheet({
  open,
  task,
  timeZone,
  now,
  isPending,
  error,
  onOpenChange,
  onSave,
  onToggleHaptic,
}: TaskDueSheetProps): ReactElement {
  const draftSignature = `${open}|${task.due_date ?? ""}|${task.due_time ?? ""}|${task.all_day ?? false}|${task.deadline_at ?? ""}|${JSON.stringify(task.repeat ?? null)}|${timeZone}`;
  const [draftState, setDraftState] = useState(() => ({
    signature: draftSignature,
    draft: getTaskDueDraft(task, timeZone, now),
  }));
  const [scheduleStep, setScheduleStep] = useState<ScheduleStepView>("date");

  if (draftState.signature !== draftSignature) {
    setDraftState({
      signature: draftSignature,
      draft: getTaskDueDraft(task, timeZone, now),
    });
  }

  useEffect(() => {
    if (!open) {
      setScheduleStep("date");
    }
  }, [open]);

  const draft = draftState.draft;
  const isRepeatStep = scheduleStep === "repeat";

  function handleApply(next: ScheduleDraft) {
    const input = buildTaskDueUpdate(task, next, timeZone);

    if (input === null) {
      onOpenChange(false);
      return;
    }

    onSave(input);
  }

  return (
    <BottomSheet
      open={open}
      onOpenChange={onOpenChange}
      onBack={isRepeatStep ? () => setScheduleStep("date") : undefined}
      title={isRepeatStep ? "Повтор задачи" : "Дата и время задачи"}
      showCloseButton
      panelAnimateLayout
      swipeToClose
      expanded
      bodyClassName="px-[15px] pt-[15px]"
    >
      <ScheduleStep
        allowDeadline
        value={draft}
        now={now}
        timeZone={timeZone}
        onChange={(patch) =>
          setDraftState((current) => ({
            ...current,
            draft: { ...current.draft, ...patch },
          }))
        }
        onApply={handleApply}
        onStepChange={setScheduleStep}
        step={scheduleStep}
        onToggleHaptic={onToggleHaptic}
        isPending={isPending}
        error={error}
      />
    </BottomSheet>
  );
}
