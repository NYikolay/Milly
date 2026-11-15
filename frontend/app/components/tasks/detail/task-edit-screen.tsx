import type { ReactElement } from "react";
import { useForm } from "react-hook-form";

import { TaskDetailView } from "~/components/tasks/detail/task-detail-view";
import { SeriesScopeSelector } from "~/components/tasks/schedule/series-scope-selector";
import { BottomSheetPrimaryAction } from "~/components/ui/bottom-sheet";
import { useUpdateTaskContent } from "~/hooks/use-update-task-content";
import type { LabelResponse } from "~/lib/labels/types";
import type { ProjectResponse } from "~/lib/projects/types";
import {
  buildTaskEditInput,
  describeTaskEditError,
  isTaskEditSubmittable,
  taskEditResolver,
} from "~/lib/tasks/task-edit";
import type { TaskEditFormValues } from "~/lib/tasks/task-edit";
import { getTaskTarget, type TaskTarget } from "~/lib/tasks/task-target";
import type { TaskEditScope, TaskResponse } from "~/lib/tasks/types";

import { TaskEditFields } from "./task-edit-fields";

export interface TaskEditScreenProps {
  task: TaskResponse;
  target?: TaskTarget;
  project?: ProjectResponse;
  labels: readonly LabelResponse[];
  timeZone: string;
  now: Date;
  isCompletionPending: boolean;
  completionError: string | null;
  isPastDueWarning: boolean;
  onToggleCompleted: () => void;
  onDelete: () => void;
  onDueClick?: () => void;
  onLabelsClick?: () => void;
  onPriorityClick?: () => void;
  onProjectClick?: () => void;
  onReminderClick?: () => void;
  scope?: TaskEditScope;
  onScopeChange?: (scope: TaskEditScope) => void;
  onSaved: (updated: TaskResponse) => void;
}

export function TaskEditScreen({
  task,
  target,
  project,
  labels,
  timeZone,
  now,
  isCompletionPending,
  completionError,
  isPastDueWarning,
  onToggleCompleted,
  onDelete,
  onDueClick,
  onLabelsClick,
  onPriorityClick,
  onProjectClick,
  onReminderClick,
  scope = "this",
  onScopeChange,
  onSaved,
}: TaskEditScreenProps): ReactElement {
  const form = useForm<TaskEditFormValues>({
    defaultValues: {
      title: task.title,
      description: task.description ?? "",
    },
    mode: "onChange",
    resolver: taskEditResolver,
  });
  const isSeries = task.series_id !== null;
  const mutationTarget =
    target ?? getTaskTarget(task) ?? {
      kind: "task" as const,
      taskId: task.id ?? 0,
    };
  const mutation = useUpdateTaskContent(
    mutationTarget,
    onSaved,
    isSeries ? scope : undefined,
  );
  const formError = mutation.isError
    ? describeTaskEditError(mutation.error)
    : null;

  function handleSubmit(values: TaskEditFormValues) {
    if (mutation.isPending) {
      return;
    }

    mutation.mutate(buildTaskEditInput(values));
  }

  return (
    <form
      aria-label="Редактирование задачи"
      className="flex flex-1 flex-col"
      noValidate
      onSubmit={form.handleSubmit(handleSubmit)}
    >
      <TaskDetailView
        header={
          <TaskEditFields
            form={form}
            isPending={mutation.isPending}
            onDescriptionChange={() => mutation.reset()}
            onTitleChange={() => mutation.reset()}
          />
        }
        footerAction={
          <div className="flex flex-col gap-[10px]">
            {isSeries ? (
              <SeriesScopeSelector
                value={scope}
                onChange={onScopeChange ?? (() => undefined)}
              />
            ) : null}
            {formError ? (
              <p
                className="px-[15px] text-[13px] leading-[1.4] text-app-destructive"
                role="alert"
              >
                {formError}
              </p>
            ) : null}
            <BottomSheetPrimaryAction
              aria-busy={mutation.isPending || undefined}
              disabled={
                !isTaskEditSubmittable({
                  title: form.watch("title"),
                  isPending: mutation.isPending,
                })
              }
              type="submit"
            >
              {mutation.isPending ? "Сохраняем…" : "Сохранить"}
            </BottomSheetPrimaryAction>
          </div>
        }
        labels={labels}
        now={now}
        onDelete={onDelete}
        onDueClick={onDueClick}
        onLabelsClick={onLabelsClick}
        onPriorityClick={onPriorityClick}
        onProjectClick={onProjectClick}
        onReminderClick={onReminderClick}
        onToggleCompleted={onToggleCompleted}
        project={project}
        task={task}
        timeZone={timeZone}
        isCompletionPending={isCompletionPending}
        completionError={completionError}
        isPastDueWarning={isPastDueWarning}
      />
    </form>
  );
}
