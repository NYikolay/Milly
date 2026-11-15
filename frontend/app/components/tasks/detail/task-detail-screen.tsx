import {
  useEffect,
  useRef,
  useState,
  type ReactElement,
  type ReactNode,
} from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { DeleteTaskModal } from "~/components/tasks/detail/delete-task-modal";
import { DeleteTaskScopeSheet } from "~/components/tasks/detail/delete-task-scope-sheet";
import { TaskDetailError } from "~/components/tasks/detail/task-detail-error";
import { TaskDetailSkeleton } from "~/components/tasks/detail/task-detail-skeleton";
import { TaskDetailView } from "~/components/tasks/detail/task-detail-view";
import { TaskDueSheet } from "~/components/tasks/detail/task-due-sheet";
import { TaskEditScreen } from "~/components/tasks/detail/task-edit-screen";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import {
  useDeleteTask,
  useTaskDetail,
  useToggleTaskDetailCompletion,
} from "~/hooks/use-task-detail";
import { useTelegramBackButton } from "~/hooks/use-telegram-back-button";
import { useTextEntryFocus } from "~/hooks/use-text-entry-focus";
import { useUpdateTaskDue } from "~/hooks/use-update-task-due";
import { ApiError } from "~/lib/api/errors";
import { shouldGoBack } from "~/lib/errors/navigation";
import { labelsQueryOptions } from "~/lib/labels/labels-query";
import { CONTENT_BOTTOM_PADDING } from "~/lib/layout";
import { projectsQueryOptions } from "~/lib/projects/projects-query";
import { getCompletionError } from "~/lib/tasks/completion-feedback";
import {
  isPastDueUncompleteError,
  shouldBlockTaskReactivation,
} from "~/lib/tasks/task-reactivation";
import {
  isDetachedTask,
  taskKey,
  taskTargetPath,
  type TaskTarget,
} from "~/lib/tasks/task-target";
import type {
  TaskDeleteScope,
  TaskEditScope,
  TaskResponse,
  TaskUpdateInput,
} from "~/lib/tasks/types";
import { useAuth } from "~/providers/auth-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface TaskDetailScreenProps {
  target: TaskTarget | null;
  mode: "view" | "edit";
}

export const DELETE_TASK_ERROR =
  "Не удалось удалить задачу. Попробуйте ещё раз.";
export const DELETE_TASKS_ERROR =
  "Не удалось удалить задачи. Попробуйте ещё раз.";

export function getDeleteTaskError(
  error: unknown,
  isSeries: boolean,
): string | null {
  if (error instanceof ApiError && error.status === 404) {
    return null;
  }

  if (!isSeries) {
    return DELETE_TASK_ERROR;
  }

  const description =
    error instanceof ApiError &&
    error.status === 400 &&
    error.message === "Series occurrence date is not on the recurrence grid"
      ? error.description
      : "";

  return description ? `${DELETE_TASKS_ERROR} ${description}` : DELETE_TASKS_ERROR;
}

export function TaskDetailScreen({
  target,
  mode,
}: TaskDetailScreenProps): ReactElement {
  const { user } = useAuth();
  const timeZone = user?.timezone ?? "UTC";
  const now = new Date();
  const { haptics } = useTelegram();
  const navigate = useNavigate();
  const onSelectTab = useBottomNavigation();

  const taskQuery = useTaskDetail(target ?? 0, target !== null);
  const task = taskQuery.data;
  const isOccurrence = target?.kind === "occurrence";
  const isSeries =
    isOccurrence || (task !== undefined && task.series_id !== null);
  const isTaskNotFound =
    taskQuery.error instanceof ApiError && taskQuery.error.status === 404;
  const projectsQuery = useQuery({
    ...projectsQueryOptions,
    enabled: task !== undefined && task.project_id !== null,
  });
  const labelsQuery = useQuery({
    ...labelsQueryOptions,
    enabled: task !== undefined && task.labels.length > 0,
  });
  const toggleMutation = useToggleTaskDetailCompletion(target ?? 0);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [isDueOpen, setIsDueOpen] = useState(false);
  const [isPastDueWarning, setIsPastDueWarning] = useState(false);
  const textEntryFocus = useTextEntryFocus();
  const [editScope, setEditScope] = useState<TaskEditScope>("this");
  const dueScopeRef = useRef<TaskEditScope>("this");
  const isMountedRef = useRef(true);
  const deleteMutation = useDeleteTask(target ?? 0, handleDeleted, {
    isSeries,
  });
  const dueScope =
    task !== undefined && task.series_id !== null
      ? () => dueScopeRef.current
      : undefined;
  const dueMutation = useUpdateTaskDue(
    target ?? 0,
    handleDueUpdated,
    dueScope,
  );
  useTelegramBackButton(handleBack);

  useEffect(() => {
    isMountedRef.current = true;

    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const editScopeKey = task === undefined ? null : taskKey(task);

  useEffect(() => {
    dueScopeRef.current = "this";
    setEditScope("this");
  }, [editScopeKey]);

  const dueAt = task?.due_at;

  useEffect(() => {
    setIsPastDueWarning(false);
  }, [dueAt]);

  function handleBack() {
    haptics.selection();
    if (shouldGoBack(window.history.state)) {
      void navigate(-1);
      return;
    }
    void navigate(
      mode === "edit" && target !== null ? taskTargetPath(target) : "/tasks",
    );
  }

  function handleDeleted() {
    if (!isMountedRef.current) return;

    setIsDeleteOpen(false);

    if (mode === "edit") {
      void navigate("/tasks", { replace: true });
      return;
    }

    handleBack();
  }

  function handleSaved() {
    if (!isMountedRef.current) return;

    if (shouldGoBack(window.history.state)) {
      void navigate(-1);
      return;
    }
    void navigate(target === null ? "/tasks" : taskTargetPath(target), {
      replace: true,
    });
  }

  function handleEditClick() {
    if (!task || target === null) return;

    haptics.selection();
    void navigate(`${taskTargetPath(target)}/edit`);
  }

  function handleToggleCompleted() {
    if (!task) return;

    const nextCompleted = task.completed_at === null;

    if (shouldBlockTaskReactivation(task, nextCompleted, new Date())) {
      toggleMutation.reset();
      setIsPastDueWarning(true);
      return;
    }

    setIsPastDueWarning(false);
    if (target === null) return;

    toggleMutation.mutate({ target, nextCompleted });
  }

  function handleDeleteOpenChange(open: boolean) {
    deleteMutation.reset();
    setIsDeleteOpen(open);
    if (open) haptics.selection();
  }

  function handleDueOpenChange(open: boolean) {
    dueMutation.reset();
    setIsDueOpen(open);
    if (open) haptics.selection();
  }

  function handleEditScopeChange(scope: TaskEditScope) {
    dueScopeRef.current = scope;
    setEditScope(scope);
  }

  function handleDueUpdated(updated: TaskResponse) {
    if (!isMountedRef.current) return;

    setIsDueOpen(false);

    if (
      isOccurrence &&
      isDetachedTask(updated) &&
      updated.id !== null
    ) {
      void navigate(`/tasks/${updated.id}`, { replace: true });
    }
  }

  function handleDueSave(input: TaskUpdateInput, scope?: TaskEditScope) {
    if (scope !== undefined) {
      dueScopeRef.current = scope;
      setEditScope(scope);
    }
    dueMutation.mutate(input);
  }

  function handleReminderClick() {
    if (!task || target === null) return;

    haptics.selection();
    void navigate(`${taskTargetPath(target)}/reminders`);
  }

  function handleLabelsClick() {
    if (!task || target === null) return;

    haptics.selection();
    void navigate(`${taskTargetPath(target)}/labels`);
  }

  function handlePriorityClick() {
    if (!task || target === null) return;

    haptics.selection();
    void navigate(`${taskTargetPath(target)}/priority`);
  }

  function handleProjectClick() {
    if (!task || target === null) return;

    haptics.selection();
    void navigate(`${taskTargetPath(target)}/project`);
  }

  const project =
    task?.project_id != null
      ? projectsQuery.data?.find((item) => item.id === task.project_id)
      : undefined;
  const completionError = getCompletionError(toggleMutation);
  const showPastDueWarning =
    task !== undefined &&
    task.completed_at !== null &&
    (isPastDueWarning || isPastDueUncompleteError(toggleMutation.error));
  const deleteError = deleteMutation.isError
    ? getDeleteTaskError(deleteMutation.error, isSeries)
    : null;
  const dueError = dueMutation.isError
    ? "Не удалось изменить срок. Попробуйте ещё раз."
    : null;

  let content: ReactNode;

  if (target === null) {
    content = (
      <TaskDetailError
        kind="not-found"
        onBack={handleBack}
        onRetry={handleBack}
      />
    );
  } else if (taskQuery.isPending) {
    content = (
      <TaskDetailSkeleton variant={mode === "edit" ? "edit" : "view"} />
    );
  } else if (isTaskNotFound) {
    content = (
      <TaskDetailError
        kind="not-found"
        onBack={handleBack}
        onRetry={handleBack}
      />
    );
  } else if (!task) {
    content = (
      <TaskDetailError
        kind="load-error"
        onBack={handleBack}
        onRetry={() => void taskQuery.refetch()}
      />
    );
  } else if (mode === "edit") {
    content = (
      <TaskEditScreen
        target={target ?? undefined}
        completionError={completionError}
        isCompletionPending={toggleMutation.isPending}
        isPastDueWarning={showPastDueWarning}
        labels={labelsQuery.data ?? []}
        now={now}
        onDelete={() => handleDeleteOpenChange(true)}
        onDueClick={() => handleDueOpenChange(true)}
        onLabelsClick={handleLabelsClick}
        onPriorityClick={handlePriorityClick}
        onProjectClick={handleProjectClick}
        onReminderClick={handleReminderClick}
        onSaved={handleSaved}
        onScopeChange={handleEditScopeChange}
        onToggleCompleted={handleToggleCompleted}
        project={project}
        scope={editScope}
        task={task}
        timeZone={timeZone}
      />
    );
  } else {
    content = (
      <TaskDetailView
        completionError={completionError}
        isCompletionPending={toggleMutation.isPending}
        isPastDueWarning={showPastDueWarning}
        labels={labelsQuery.data ?? []}
        now={now}
        onDelete={() => handleDeleteOpenChange(true)}
        onDueClick={() => handleDueOpenChange(true)}
        onEditClick={handleEditClick}
        onLabelsClick={handleLabelsClick}
        onPriorityClick={handlePriorityClick}
        onProjectClick={handleProjectClick}
        onReminderClick={handleReminderClick}
        onToggleCompleted={handleToggleCompleted}
        project={project}
        task={task}
        timeZone={timeZone}
      />
    );
  }

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        onBlur={textEntryFocus.onBlur}
        onFocus={textEntryFocus.onFocus}
        style={{
          paddingBottom: CONTENT_BOTTOM_PADDING,
        }}
      >
        {content}
      </div>
      <BottomNavigationDock
        active="tasks"
        hidden={textEntryFocus.isTextEntryFocused}
        onSelect={onSelectTab}
      />
      {task && !isTaskNotFound ? (
        isSeries ? (
          <DeleteTaskScopeSheet
            error={deleteError}
            isPending={deleteMutation.isPending}
            onConfirm={(scope: TaskDeleteScope) =>
              deleteMutation.mutate(scope)
            }
            onOpenChange={handleDeleteOpenChange}
            open={isDeleteOpen}
          />
        ) : (
          <DeleteTaskModal
            error={deleteError}
            isPending={deleteMutation.isPending}
            onConfirm={() => deleteMutation.mutate()}
            onOpenChange={handleDeleteOpenChange}
            open={isDeleteOpen}
          />
        )
      ) : null}
      {task && !isTaskNotFound ? (
        <TaskDueSheet
          error={dueError}
          isPending={dueMutation.isPending}
          now={now}
          onOpenChange={handleDueOpenChange}
          onSave={handleDueSave}
          onScopeChange={handleEditScopeChange}
          onToggleHaptic={() => haptics.selection()}
          open={isDueOpen}
          scope={editScope}
          task={task}
          timeZone={timeZone}
        />
      ) : null}
    </main>
  );
}
