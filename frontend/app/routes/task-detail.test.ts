import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import type { TaskTarget } from "~/lib/tasks/task-target";
import type {
  TaskDeleteScope,
  TaskResponse,
  TaskUpdateInput,
} from "~/lib/tasks/types";

interface TaskQueryState {
  isPending: boolean;
  data: TaskResponse | undefined;
  error: Error | null;
  refetch: () => void;
}

interface ToggleState {
  isPending: boolean;
  isError: boolean;
  error: unknown;
  mutate: (variables: {
    target: TaskTarget;
    nextCompleted: boolean;
  }) => void;
  reset: () => void;
}

interface TaskDetailViewState {
  isPastDueWarning?: boolean;
  onToggleCompleted: () => void;
  onDueClick?: () => void;
  onEditClick?: () => void;
  onLabelsClick?: () => void;
  onPriorityClick?: () => void;
  onProjectClick?: () => void;
  onReminderClick?: () => void;
}

interface TaskDueSheetState {
  open: boolean;
  task: TaskResponse;
  timeZone: string;
  isPending: boolean;
  error: string | null;
  onSave: (input: TaskUpdateInput) => void;
  onOpenChange: (open: boolean) => void;
}

interface DeleteTaskScopeSheetState {
  open: boolean;
  isPending: boolean;
  error: string | null;
  onConfirm: (scope: TaskDeleteScope) => void;
  onOpenChange: (open: boolean) => void;
}

const routeState = vi.hoisted(() => ({
  params: { id: "42" } as Record<string, string | undefined>,
  taskArgs: undefined as [TaskTarget | number, boolean] | undefined,
  task: undefined as TaskQueryState | undefined,
  toggle: {
    isPending: false,
    isError: false,
    error: null,
    mutate: (_variables: {
      target: TaskTarget;
      nextCompleted: boolean;
    }): void => {},
    reset: (): void => {},
  } as ToggleState,
  dueOpen: undefined as boolean | undefined,
  dueProps: undefined as TaskDueSheetState | undefined,
  dueMutate: ((_input: TaskUpdateInput): void => {}) as (
    input: TaskUpdateInput,
  ) => void,
  dueReset: (): void => {},
  duePending: false,
  dueError: false,
  onUpdated: undefined as ((updated: TaskResponse) => void) | undefined,
  viewProps: undefined as TaskDetailViewState | undefined,
  navigate: vi.fn(),
  bottomNavActive: undefined as string | undefined,
  onDeleted: undefined as (() => void) | undefined,
  onConfirmDelete: undefined as (() => void) | undefined,
  onBack: undefined as (() => void) | undefined,
  onRetry: undefined as (() => void) | undefined,
  deleteIsSeries: undefined as boolean | undefined,
  deleteTarget: undefined as TaskTarget | number | undefined,
  deleteScope: undefined as TaskDeleteScope | undefined,
  deletePending: false,
  deleteError: null as Error | null,
  deleteModalError: undefined as string | null | undefined,
  scopeProps: undefined as DeleteTaskScopeSheetState | undefined,
}));

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: () => ({ data: [] }),
}));

vi.mock("react-router", () => ({
  useParams: () => routeState.params,
  useNavigate: () => routeState.navigate,
}));

vi.mock("~/hooks/use-task-detail", () => ({
  useTaskDetail: (target: TaskTarget | number, enabled: boolean) => {
    routeState.taskArgs = [target, enabled];
    return routeState.task;
  },
  useToggleTaskDetailCompletion: () => routeState.toggle,
  useDeleteTask: (
    target: TaskTarget | number,
    onDeleted: () => void,
    options?: { isSeries: boolean },
  ) => {
    routeState.onDeleted = onDeleted;
    routeState.deleteTarget = target;
    routeState.deleteIsSeries = options?.isSeries;

    return {
      mutate: (scope?: TaskDeleteScope) => {
        routeState.deleteScope = scope;
        onDeleted();
      },
      isPending: routeState.deletePending,
      isError: routeState.deleteError !== null,
      error: routeState.deleteError,
      reset: vi.fn(),
    };
  },
}));

vi.mock("~/hooks/use-update-task-due", () => ({
  useUpdateTaskDue: (
    _target: TaskTarget | number,
    onUpdated: (updated: TaskResponse) => void,
  ) => {
    routeState.onUpdated = onUpdated;

    return {
      mutate: routeState.dueMutate,
      reset: routeState.dueReset,
      isPending: routeState.duePending,
      isError: routeState.dueError,
    };
  },
}));

vi.mock("~/hooks/use-bottom-navigation", () => ({
  useBottomNavigation: () => () => undefined,
}));

vi.mock("~/hooks/use-telegram-back-button", () => ({
  useTelegramBackButton: () => undefined,
}));

vi.mock("~/providers/auth-provider", () => ({
  useAuth: () => ({ user: { timezone: "UTC" } }),
}));

vi.mock("~/providers/telegram-provider", () => ({
  useTelegram: () => ({
    haptics: {
      selection: () => undefined,
      impact: () => undefined,
    },
  }),
}));

vi.mock("~/components/home/bottom-navigation-dock", () => ({
  BottomNavigationDock: ({ active }: { active?: string }) => {
    routeState.bottomNavActive = active;

    return null;
  },
}));

vi.mock("~/components/tasks/detail/task-detail-view", () => ({
  TaskDetailView: (props: TaskDetailViewState) => {
    routeState.viewProps = props;

    return createElement("div", null, "VIEW");
  },
}));

vi.mock("~/components/tasks/detail/task-edit-screen", () => ({
  TaskEditScreen: () => null,
}));

vi.mock("~/components/tasks/detail/task-detail-error", () => ({
  TaskDetailError: ({
    kind,
    onBack,
    onRetry,
  }: {
    kind: string;
    onBack: () => void;
    onRetry: () => void;
  }) => {
    routeState.onBack = onBack;
    routeState.onRetry = onRetry;

    return createElement("div", null, `ERROR:${kind}`);
  },
}));

vi.mock("~/components/tasks/detail/task-due-sheet", () => ({
  TaskDueSheet: (props: TaskDueSheetState) => {
    routeState.dueProps = props;
    routeState.dueOpen = props.open;

    return null;
  },
}));

vi.mock("~/components/tasks/detail/task-detail-skeleton", () => ({
  TaskDetailSkeleton: () => createElement("div", null, "SKELETON"),
}));

vi.mock("~/components/tasks/detail/delete-task-modal", () => ({
  DeleteTaskModal: ({
    onConfirm,
    error,
  }: {
    onConfirm: () => void;
    error: string | null;
  }) => {
    routeState.onConfirmDelete = onConfirm;
    routeState.deleteModalError = error;

    return null;
  },
}));

vi.mock("~/components/tasks/detail/delete-task-scope-sheet", () => ({
  DeleteTaskScopeSheet: (props: DeleteTaskScopeSheetState) => {
    routeState.scopeProps = props;

    return null;
  },
}));

import TaskDetail from "./task-detail";
import TaskEdit from "./task-edit";
import TaskOccurrenceDetail from "./task-occurrence-detail";

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 42,
    series_id: null,
    project_id: null,
    title: "Записаться к доктору",
    description: null,
    priority: "neither",
    due_date: "2026-11-08",
    due_time: "15:00:00",
    all_day: false,
    timezone: "Europe/Moscow",
    due_at: "2026-11-08T12:00:00.000Z",
    deadline_at: null,
    repeat: null,
    occurrence_on: null,
    is_virtual: false,
    is_exception: false,
    recurrence_locked: false,
    completed_at: null,
    reminders_enabled: false,
    labels: [],
    reminders: [],
    created_at: "2026-11-08T09:00:00.000Z",
    updated_at: "2026-11-08T09:00:00.000Z",
    ...overrides,
  };
}

function renderRoute(): string {
  return renderToStaticMarkup(createElement(TaskDetail));
}

describe("TaskDetail route", () => {
  beforeEach(() => {
    routeState.params = { id: "42" };
    routeState.taskArgs = undefined;
    routeState.task = {
      isPending: false,
      data: task(),
      error: null,
      refetch: vi.fn(),
    };
    routeState.toggle = {
      isPending: false,
      isError: false,
      error: null,
      mutate: vi.fn(),
      reset: vi.fn(),
    };
    routeState.dueOpen = undefined;
    routeState.dueProps = undefined;
    routeState.dueMutate = vi.fn();
    routeState.dueReset = vi.fn();
    routeState.duePending = false;
    routeState.dueError = false;
    routeState.onUpdated = undefined;
    routeState.viewProps = undefined;
    routeState.navigate.mockClear();
    routeState.bottomNavActive = undefined;
    routeState.onDeleted = undefined;
    routeState.onConfirmDelete = undefined;
    routeState.onBack = undefined;
    routeState.onRetry = undefined;
    routeState.deleteIsSeries = undefined;
    routeState.deleteTarget = undefined;
    routeState.deleteScope = undefined;
    routeState.deletePending = false;
    routeState.deleteError = null;
    routeState.deleteModalError = undefined;
    routeState.scopeProps = undefined;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("shows the skeleton while the task is loading", () => {
    routeState.task = {
      isPending: true,
      data: undefined,
      error: null,
      refetch: vi.fn(),
    };

    expect(renderRoute()).toContain("SKELETON");
  });

  it("shows the view when the task is loaded", () => {
    routeState.task = {
      isPending: false,
      data: task(),
      error: null,
      refetch: vi.fn(),
    };

    expect(renderRoute()).toContain("VIEW");
    expect(routeState.bottomNavActive).toBe("tasks");
    expect(routeState.taskArgs).toEqual([
      { kind: "task", taskId: 42 },
      true,
    ]);
  });

  it("shows not found for a 404", () => {
    routeState.task = {
      isPending: false,
      data: undefined,
      error: new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
      refetch: vi.fn(),
    };

    expect(renderRoute()).toContain("ERROR:not-found");
  });

  it("shows a load error for a non-404 failure", () => {
    routeState.task = {
      isPending: false,
      data: undefined,
      error: new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
      refetch: vi.fn(),
    };

    expect(renderRoute()).toContain("ERROR:load-error");
  });

  it("retries the task query from the load error state", () => {
    routeState.task = {
      isPending: false,
      data: undefined,
      error: new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.onRetry?.();

    expect(routeState.task.refetch).toHaveBeenCalledTimes(1);
  });

  it("falls back to /tasks from the error back button without history", () => {
    vi.stubGlobal("window", { history: { state: {} } });
    routeState.task = {
      isPending: false,
      data: undefined,
      error: new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.onBack?.();

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks");
  });

  it("shows not found for an invalid id without a request", () => {
    routeState.params = { id: "abc" };

    expect(renderRoute()).toContain("ERROR:not-found");
    expect(routeState.taskArgs).toEqual([0, false]);
  });

  it("keeps cached task data when a background refetch fails", () => {
    routeState.task = {
      isPending: false,
      data: task(),
      error: new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
      }),
      refetch: vi.fn(),
    };

    expect(renderRoute()).toContain("VIEW");
  });

  it("shows not found when a background refetch returns a 404", () => {
    routeState.task = {
      isPending: false,
      data: task(),
      error: new ApiError("Not found", {
        status: 404,
        code: "not_found",
        requestId: "test",
      }),
      refetch: vi.fn(),
    };

    expect(renderRoute()).toContain("ERROR:not-found");
  });

  it("returns back after deletion", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });
    routeState.task = {
      isPending: false,
      data: task(),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.onConfirmDelete?.();

    expect(routeState.navigate).toHaveBeenCalledWith(-1);
  });

  it("falls back to /tasks after deletion without history", () => {
    vi.stubGlobal("window", { history: { state: { idx: 0 } } });
    routeState.task = {
      isPending: false,
      data: task(),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.onConfirmDelete?.();

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks");
  });

  it("uses the delete modal for a one-off task", () => {
    renderRoute();

    expect(routeState.onConfirmDelete).toBeDefined();
    expect(routeState.scopeProps).toBeUndefined();
    expect(routeState.deleteIsSeries).toBe(false);
    expect(routeState.deleteTarget).toEqual({ kind: "task", taskId: 42 });
  });

  it("uses the scope sheet for a series task", () => {
    routeState.task = {
      isPending: false,
      data: task({ series_id: 5 }),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();

    expect(routeState.scopeProps).toBeDefined();
    expect(routeState.onConfirmDelete).toBeUndefined();
    expect(routeState.deleteIsSeries).toBe(true);
    expect(routeState.deleteTarget).toEqual({ kind: "task", taskId: 42 });
  });

  it("deletes a series task with the selected scope", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });
    routeState.task = {
      isPending: false,
      data: task({ series_id: 5 }),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.scopeProps?.onConfirm("this_and_following");

    expect(routeState.deleteScope).toBe("this_and_following");
    expect(routeState.navigate).toHaveBeenCalledWith(-1);
  });

  it("passes the off-grid error to the scope sheet without closing it", () => {
    routeState.task = {
      isPending: false,
      data: task({ series_id: 5 }),
      error: null,
      refetch: vi.fn(),
    };
    routeState.deleteError = new ApiError(
      "Series occurrence date is not on the recurrence grid",
      {
        status: 400,
        code: "bad_request",
        requestId: "test",
        description: "Эту дату нельзя использовать для усечения серии.",
      },
    );

    renderRoute();

    expect(routeState.scopeProps?.error).toBe(
      "Не удалось удалить задачи. Попробуйте ещё раз. Эту дату нельзя использовать для усечения серии.",
    );
    expect(routeState.onDeleted).toBeDefined();
  });

  it("does not append the raw description for other series failures", () => {
    for (const error of [
      new ApiError("Bad request", {
        status: 400,
        code: "bad_request",
        requestId: "test",
        description: "Bad request details",
      }),
      new ApiError("Server error", {
        status: 500,
        code: "internal_error",
        requestId: "test",
        description: "Internal",
      }),
    ]) {
      routeState.task = {
        isPending: false,
        data: task({ series_id: 5 }),
        error: null,
        refetch: vi.fn(),
      };
      routeState.deleteError = error;

      renderRoute();

      expect(routeState.scopeProps?.error).toBe(
        "Не удалось удалить задачи. Попробуйте ещё раз.",
      );
    }
  });

  it("keeps the singular delete error for a one-off task", () => {
    routeState.deleteError = new ApiError("Server error", {
      status: 500,
      code: "internal_error",
      requestId: "test",
      description: "Internal",
    });

    renderRoute();

    expect(routeState.deleteModalError).toBe(
      "Не удалось удалить задачу. Попробуйте ещё раз.",
    );
  });

  it("does not pass the delete error to the modal on a 404", () => {
    routeState.deleteError = new ApiError("Not found", {
      status: 404,
      code: "not_found",
      requestId: "test",
    });

    renderRoute();

    expect(routeState.scopeProps).toBeUndefined();
    expect(routeState.onConfirmDelete).toBeDefined();
    expect(routeState.deleteModalError).toBeNull();
  });

  it("replaces with /tasks after deleting from edit mode", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });

    renderToStaticMarkup(createElement(TaskEdit));
    routeState.onConfirmDelete?.();

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks", {
      replace: true,
    });
  });

  it("blocks reactivation of a completed one-off task due yesterday", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-08T10:00:00Z"));
    routeState.task = {
      isPending: false,
      data: task({
        series_id: null,
        completed_at: "2026-11-07T12:00:00.000Z",
        due_at: "2026-11-07T12:00:00.000Z",
      }),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.viewProps?.onToggleCompleted();

    expect(routeState.toggle.reset).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("blocks reactivation of a completed series task due yesterday", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-08T10:00:00Z"));
    routeState.task = {
      isPending: false,
      data: task({
        series_id: 5,
        completed_at: "2026-11-07T12:00:00.000Z",
        due_at: "2026-11-07T12:00:00.000Z",
      }),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.viewProps?.onToggleCompleted();

    expect(routeState.toggle.reset).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("blocks reactivation of a completed task due today with an earlier time", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-08T10:00:00Z"));
    routeState.task = {
      isPending: false,
      data: task({
        completed_at: "2026-11-08T08:00:00.000Z",
        due_at: "2026-11-08T07:00:00.000Z",
      }),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.viewProps?.onToggleCompleted();

    expect(routeState.toggle.reset).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("blocks reactivation using the click-time instant after render", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-08T10:00:00Z"));
    routeState.task = {
      isPending: false,
      data: task({
        completed_at: "2026-11-08T08:00:00.000Z",
        due_at: "2026-11-08T10:30:00.000Z",
      }),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();
    vi.setSystemTime(new Date("2026-11-08T10:30:00Z"));
    routeState.viewProps?.onToggleCompleted();

    expect(routeState.toggle.reset).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("sends reactivation of a completed task due today with a later time", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-08T10:00:00Z"));
    routeState.task = {
      isPending: false,
      data: task({
        completed_at: "2026-11-08T08:00:00.000Z",
        due_at: "2026-11-08T12:00:00.000Z",
      }),
      error: null,
      refetch: vi.fn(),
    };

    renderRoute();
    routeState.viewProps?.onToggleCompleted();

    expect(routeState.toggle.mutate).toHaveBeenCalledWith({
      target: { kind: "task", taskId: 42 },
      nextCompleted: false,
    });
  });

  it("shows the past-due warning for a past-due uncomplete error", () => {
    routeState.task = {
      isPending: false,
      data: task({ completed_at: "2026-11-07T12:00:00.000Z" }),
      error: null,
      refetch: vi.fn(),
    };
    routeState.toggle = {
      isPending: false,
      isError: true,
      error: new ApiError("Task due date is in the past", {
        status: 400,
        code: "bad_request",
        requestId: "test",
      }),
      mutate: vi.fn(),
      reset: vi.fn(),
    };

    renderRoute();

    expect(routeState.viewProps?.isPastDueWarning).toBe(true);
  });

  it("opens the due sheet from the due row", () => {
    renderRoute();
    routeState.viewProps?.onDueClick?.();
    expect(routeState.dueReset).toHaveBeenCalled();
  });

  it("opens the priority screen from the priority row", () => {
    renderRoute();
    routeState.viewProps?.onPriorityClick?.();
    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/42/priority");
  });

  it("opens task editing from the edit content row", () => {
    renderRoute();
    routeState.viewProps?.onEditClick?.();

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/42/edit");
  });

  it("opens the project screen from the project row", () => {
    renderRoute();
    routeState.viewProps?.onProjectClick?.();
    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/42/project");
  });

  it("opens the reminders screen from the reminder row", () => {
    renderRoute();
    routeState.viewProps?.onReminderClick?.();
    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/42/reminders");
  });

  it("opens the labels screen from the labels row", () => {
    renderRoute();
    routeState.viewProps?.onLabelsClick?.();
    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/42/labels");
  });

  it("passes the task, timezone, pending and error to the due sheet", () => {
    routeState.duePending = true;
    routeState.dueError = true;
    renderRoute();
    expect(routeState.dueProps?.task.id).toBe(42);
    expect(routeState.dueProps?.timeZone).toBe("UTC");
    expect(routeState.dueProps?.isPending).toBe(true);
    expect(routeState.dueProps?.error).toBe(
      "Не удалось изменить срок. Попробуйте ещё раз.",
    );
  });

  it("saves due changes through the mutation", () => {
    renderRoute();
    routeState.dueProps?.onSave({
      due_date: "2026-11-09",
      due_time: "16:00:00",
      all_day: false,
    });
    expect(routeState.dueMutate).toHaveBeenCalledWith({
      due_date: "2026-11-09",
      due_time: "16:00:00",
      all_day: false,
    });
  });

  function occurrenceTask(overrides: Partial<TaskResponse> = {}): TaskResponse {
    return task({
      id: null,
      series_id: 7,
      occurrence_on: "2026-11-06",
      is_virtual: true,
      ...overrides,
    });
  }

  function renderOccurrenceRoute(): string {
    routeState.params = { seriesId: "7", occurrenceOn: "2026-11-06" };

    return renderToStaticMarkup(createElement(TaskOccurrenceDetail));
  }

  it("loads a virtual occurrence by its occurrence target", () => {
    routeState.task = {
      isPending: false,
      data: occurrenceTask(),
      error: null,
      refetch: vi.fn(),
    };

    expect(renderOccurrenceRoute()).toContain("VIEW");
    expect(routeState.taskArgs).toEqual([
      { kind: "occurrence", seriesId: 7, occurrenceOn: "2026-11-06" },
      true,
    ]);
    expect(routeState.deleteTarget).toEqual({
      kind: "occurrence",
      seriesId: 7,
      occurrenceOn: "2026-11-06",
    });
    expect(routeState.deleteIsSeries).toBe(true);
  });

  it("shows not found for invalid occurrence params without a request", () => {
    routeState.params = { seriesId: "abc", occurrenceOn: "2026-11-06" };

    expect(renderToStaticMarkup(createElement(TaskOccurrenceDetail))).toContain(
      "ERROR:not-found",
    );
    expect(routeState.taskArgs).toEqual([0, false]);
  });

  it("navigates occurrence detail rows within the occurrence path", () => {
    routeState.task = {
      isPending: false,
      data: occurrenceTask(),
      error: null,
      refetch: vi.fn(),
    };

    renderOccurrenceRoute();
    routeState.viewProps?.onEditClick?.();
    routeState.viewProps?.onPriorityClick?.();
    routeState.viewProps?.onProjectClick?.();
    routeState.viewProps?.onReminderClick?.();
    routeState.viewProps?.onLabelsClick?.();

    const base = "/tasks/series/7/occurrences/2026-11-06";

    expect(routeState.navigate).toHaveBeenCalledWith(`${base}/edit`);
    expect(routeState.navigate).toHaveBeenCalledWith(`${base}/priority`);
    expect(routeState.navigate).toHaveBeenCalledWith(`${base}/project`);
    expect(routeState.navigate).toHaveBeenCalledWith(`${base}/reminders`);
    expect(routeState.navigate).toHaveBeenCalledWith(`${base}/labels`);
  });

  it("toggles a virtual occurrence by its occurrence target", () => {
    routeState.task = {
      isPending: false,
      data: occurrenceTask(),
      error: null,
      refetch: vi.fn(),
    };

    renderOccurrenceRoute();
    routeState.viewProps?.onToggleCompleted();

    expect(routeState.toggle.mutate).toHaveBeenCalledWith({
      target: { kind: "occurrence", seriesId: 7, occurrenceOn: "2026-11-06" },
      nextCompleted: true,
    });
  });

  it("navigates to the detached task after stopping repetition from an occurrence", () => {
    routeState.task = {
      isPending: false,
      data: occurrenceTask(),
      error: null,
      refetch: vi.fn(),
    };

    renderOccurrenceRoute();
    routeState.onUpdated?.(task({ id: 99, series_id: null }));

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/99", {
      replace: true,
    });
  });

  it("keeps the occurrence route for an update that stays in the series", () => {
    routeState.task = {
      isPending: false,
      data: occurrenceTask(),
      error: null,
      refetch: vi.fn(),
    };

    renderOccurrenceRoute();
    routeState.onUpdated?.(task({ id: 42, series_id: 7 }));

    expect(routeState.navigate).not.toHaveBeenCalled();
  });
});
