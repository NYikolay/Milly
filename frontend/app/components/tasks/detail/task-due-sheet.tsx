import { useEffect, useState } from "react";
import type { ReactElement } from "react";

import {
  ScheduleStep,
  type ScheduleStepView,
} from "~/components/tasks/schedule/schedule-step";
import { SeriesScopeSelector } from "~/components/tasks/schedule/series-scope-selector";
import { BottomSheet } from "~/components/ui/bottom-sheet";
import {
  buildScheduleUpdate,
  getScheduleDraft,
  scheduleUpdateRequiresAllScope,
  type ScheduleDraft,
  type ScheduleSource,
  type TaskScheduleUpdate,
} from "~/lib/tasks/schedule";
import type {
  TaskEditScope,
  TaskRepeat,
  TaskResponse,
  TaskUpdateInput,
} from "~/lib/tasks/types";

import { StopRepeatingModal } from "./stop-repeating-modal";

export interface TaskDueSheetProps {
  open: boolean;
  task: TaskResponse;
  timeZone: string;
  now: Date;
  isPending: boolean;
  error: string | null;
  scope?: TaskEditScope;
  onScopeChange?: (scope: TaskEditScope) => void;
  requiresAllScope?: boolean;
  onOpenChange: (open: boolean) => void;
  onSave: (input: TaskUpdateInput, scope?: TaskEditScope) => void;
  onToggleHaptic?: () => void;
}

interface TaskDueScopeSource {
  series_id: number | null;
  repeat?: TaskRepeat | null;
}

function toScheduleSource(task: TaskResponse): ScheduleSource {
  return {
    due_date: task.due_date,
    due_time: task.due_time,
    all_day: task.all_day,
    deadline_at: task.deadline_at,
    repeat: task.repeat,
  };
}

function getTaskDueDraft(
  task: TaskResponse,
  timeZone: string,
  now: Date,
): ScheduleDraft {
  return getScheduleDraft(toScheduleSource(task), timeZone, now);
}

function buildTaskDueUpdate(
  task: TaskResponse,
  draft: ScheduleDraft,
  timeZone: string,
): TaskScheduleUpdate | null {
  return buildScheduleUpdate(toScheduleSource(task), draft, timeZone);
}

export function shouldShowTaskDueScopeSelector(
  task: TaskDueScopeSource,
  update: TaskScheduleUpdate | null,
  requiresAllScope = false,
): boolean {
  if (task.series_id === null || requiresAllScope) {
    return false;
  }

  return (
    update === null ||
    !scheduleUpdateRequiresAllScope({ repeat: task.repeat ?? null }, update)
  );
}

export function resolveTaskDueScope(
  task: TaskDueScopeSource,
  update: TaskScheduleUpdate | null,
  scope: TaskEditScope = "this",
  requiresAllScope = false,
): TaskEditScope | undefined {
  if (task.series_id === null) {
    return undefined;
  }

  if (
    requiresAllScope ||
    (update !== null &&
      scheduleUpdateRequiresAllScope({ repeat: task.repeat ?? null }, update))
  ) {
    return "all";
  }

  return scope;
}

export function shouldStopRepeating(
  task: TaskDueScopeSource,
  nextRepeat: TaskRepeat | null | undefined,
): boolean {
  return (
    task.series_id !== null &&
    (task.repeat ?? null) !== null &&
    nextRepeat === null
  );
}

export function TaskDueSheet({
  open,
  task,
  timeZone,
  now,
  isPending,
  error,
  scope = "this",
  onScopeChange,
  requiresAllScope = false,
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
  const [isStopOpen, setIsStopOpen] = useState(false);
  const [stopDraft, setStopDraft] = useState<ScheduleDraft | null>(null);

  if (draftState.signature !== draftSignature) {
    setDraftState({
      signature: draftSignature,
      draft: getTaskDueDraft(task, timeZone, now),
    });
  }

  useEffect(() => {
    if (!open) {
      setScheduleStep("date");
      setIsStopOpen(false);
      setStopDraft(null);
    }
  }, [open]);

  const draft = draftState.draft;
  const isRepeatStep = scheduleStep === "repeat";
  const draftUpdate = buildTaskDueUpdate(task, draft, timeZone);
  const showScopeSelector = shouldShowTaskDueScopeSelector(
    task,
    draftUpdate,
    requiresAllScope,
  );

  function applyDraftPatch(patch: Partial<ScheduleDraft>) {
    setDraftState((current) => ({
      ...current,
      draft: { ...current.draft, ...patch },
    }));
  }

  function handleDraftChange(patch: Partial<ScheduleDraft>) {
    if (shouldStopRepeating(task, patch.repeat)) {
      setStopDraft({ ...draft, ...patch });
      setIsStopOpen(true);
      return;
    }

    applyDraftPatch(patch);
  }

  function handleApply(next: ScheduleDraft) {
    const input = buildTaskDueUpdate(task, next, timeZone);

    if (input === null) {
      onOpenChange(false);
      return;
    }

    const nextScope = resolveTaskDueScope(
      task,
      input,
      scope,
      requiresAllScope,
    );

    if (nextScope === undefined) {
      onSave(input);
      return;
    }

    onScopeChange?.(nextScope);
    onSave(input, nextScope);
  }

  function handleStopOpenChange(nextOpen: boolean) {
    setIsStopOpen(nextOpen);

    if (!nextOpen) {
      setStopDraft(null);
    }
  }

  function handleStopConfirm() {
    const next = stopDraft ?? { ...draft, repeat: null };

    setStopDraft(null);
    applyDraftPatch({ repeat: null });

    const input = buildTaskDueUpdate(task, next, timeZone);

    if (input === null) {
      setIsStopOpen(false);
      return;
    }

    onScopeChange?.("all");
    onSave(input, "all");
  }

  return (
    <>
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
          repeatLocked={task.recurrence_locked === true}
          onChange={handleDraftChange}
          onApply={handleApply}
          onStepChange={setScheduleStep}
          step={scheduleStep}
          onToggleHaptic={onToggleHaptic}
          isPending={isPending}
          error={error}
          footerSlot={
            showScopeSelector ? (
              <SeriesScopeSelector
                value={scope}
                onChange={onScopeChange ?? (() => undefined)}
                hintClassName="px-0"
              />
            ) : null
          }
        />
      </BottomSheet>
      <StopRepeatingModal
        error={error}
        isPending={isPending}
        onConfirm={handleStopConfirm}
        onOpenChange={handleStopOpenChange}
        open={isStopOpen}
      />
    </>
  );
}
