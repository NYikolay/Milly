import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import type { TaskTarget } from "~/lib/tasks/task-target";
import type { TaskResponse, TaskUpdateInput } from "~/lib/tasks/types";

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
  mutate: (variables: { taskId: number; nextCompleted: boolean }) => void;
  reset: () => void;
}

interface TaskDetailViewState {
  isPastDueWarning?: boolean;
  onToggleCompleted: () => void;
  onEditClick?: () => void;
}

interface TaskEditScreenState {
  task: TaskResponse;
  onSaved: (updated: TaskResponse) => void;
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

const routeState = vi.hoisted(() => ({
  params: { id: "42" } as Record<string, string | undefined>,
  taskArgs: undefined as [TaskTarget | number, boolean] | undefined,
  task: undefined as TaskQueryState | undefined,
  toggle: {
    isPending: false,
    isError: false,
    error: null,
    mutate: (_variables: {
      taskId: number;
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
  onUpdated: undefined as (() => void) | undefined,
  editProps: undefined as TaskEditScreenState | undefined,
  viewProps: undefined as TaskDetailViewState | undefined,
  skeletonVariant: undefined as string | undefined,
  navigate: vi.fn(),
  bottomNavActive: undefined as string | undefined,
  bottomNavHidden: undefined as boolean | undefined,
  onDeleted: undefined as (() => void) | undefined,
  onConfirmDelete: undefined as (() => void) | undefined,
  onBack: undefined as (() => void) | undefined,
  onRetry: undefined as (() => void) | undefined,
  showSeriesWarning: undefined as boolean | undefined,
  effectCleanups: [] as Array<() => void>,
  stateSlots: [] as unknown[],
  stateCursor: 0,
}));

vi.mock("react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react")>();

  return {
    ...actual,
    useState: (initial: unknown) => {
      const index = routeState.stateCursor++;

      if (!(index in routeState.stateSlots)) {
        routeState.stateSlots[index] =
          typeof initial === "function" ? (initial as () => unknown)() : initial;
      }

      function setState(next: unknown): void {
        const previous = routeState.stateSlots[index];

        routeState.stateSlots[index] =
          typeof next === "function"
            ? (next as (previous: unknown) => unknown)(previous)
            : next;
      }

      return [routeState.stateSlots[index], setState];
    },
    useEffect: (effect: () => void | (() => void)) => {
      const cleanup = effect();

      if (typeof cleanup === "function") {
        routeState.effectCleanups.push(cleanup);
      }
    },
  };
});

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
  useDeleteTask: (_target: TaskTarget | number, onDeleted: () => void) => {
    routeState.onDeleted = onDeleted;

    return {
      mutate: () => onDeleted(),
      isPending: false,
      isError: false,
      error: null,
      reset: vi.fn(),
    };
  },
}));

vi.mock("~/hooks/use-update-task-due", () => ({
  useUpdateTaskDue: (_target: TaskTarget | number, onUpdated: () => void) => {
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
  BottomNavigationDock: ({
    active,
    hidden,
  }: {
    active?: string;
    hidden?: boolean;
  }) => {
    routeState.bottomNavActive = active;
    routeState.bottomNavHidden = hidden;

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
  TaskEditScreen: (props: TaskEditScreenState) => {
    routeState.editProps = props;
    return createElement("div", null, "EDIT_VIEW");
  },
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
  TaskDetailSkeleton: ({ variant }: { variant?: string }) => {
    routeState.skeletonVariant = variant;

    return createElement("div", null, "SKELETON");
  },
}));

vi.mock("~/components/tasks/detail/delete-task-modal", () => ({
  DeleteTaskModal: ({
    onConfirm,
    showSeriesWarning,
  }: {
    onConfirm: () => void;
    showSeriesWarning: boolean;
  }) => {
    routeState.onConfirmDelete = onConfirm;
    routeState.showSeriesWarning = showSeriesWarning;

    return null;
  },
}));

import TaskEdit from "./task-edit";
import TaskOccurrenceEdit from "./task-occurrence-edit";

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
  routeState.stateCursor = 0;

  return renderToStaticMarkup(createElement(TaskEdit));
}

describe("TaskEdit route", () => {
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
    routeState.editProps = undefined;
    routeState.viewProps = undefined;
    routeState.skeletonVariant = undefined;
    routeState.navigate.mockClear();
    routeState.bottomNavActive = undefined;
    routeState.bottomNavHidden = undefined;
    routeState.onDeleted = undefined;
    routeState.onConfirmDelete = undefined;
    routeState.onBack = undefined;
    routeState.onRetry = undefined;
    routeState.showSeriesWarning = undefined;
    routeState.effectCleanups.length = 0;
    routeState.stateSlots.length = 0;
    routeState.stateCursor = 0;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("shows the edit skeleton while the task is loading", () => {
    routeState.task = {
      isPending: true,
      data: undefined,
      error: null,
      refetch: vi.fn(),
    };

    const html = renderRoute();

    expect(html).toContain("SKELETON");
    expect(routeState.skeletonVariant).toBe("edit");
  });

  it("falls back to /tasks for an invalid id without history", () => {
    routeState.params = { id: "abc" };
    vi.stubGlobal("window", { history: { state: {} } });

    const html = renderRoute();

    expect(html).toContain("ERROR:not-found");
    expect(routeState.taskArgs).toEqual([0, false]);

    routeState.onBack?.();

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks");
    expect(routeState.navigate).not.toHaveBeenCalledWith("/tasks/0");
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

  it("shows the edit screen when the task is loaded", () => {
    const html = renderRoute();

    expect(html).toContain("EDIT_VIEW");
    expect(routeState.editProps?.task.id).toBe(42);
    expect(routeState.taskArgs).toEqual([
      { kind: "task", taskId: 42 },
      true,
    ]);
    expect(routeState.viewProps).toBeUndefined();
    expect(routeState.bottomNavActive).toBe("tasks");
    expect(routeState.bottomNavHidden).toBe(false);
  });

  it("hides the bottom navigation while a text field is focused", () => {
    routeState.stateSlots[3] = true;

    renderRoute();

    expect(routeState.bottomNavHidden).toBe(true);
  });

  it("goes back after saving when history allows", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });

    renderRoute();
    routeState.editProps?.onSaved(task({ title: "Новое название" }));

    expect(routeState.navigate).toHaveBeenCalledWith(-1);
  });

  it("replaces with the detail path after saving without history", () => {
    vi.stubGlobal("window", { history: { state: {} } });

    renderRoute();
    routeState.editProps?.onSaved(task({ title: "Новое название" }));

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/42", {
      replace: true,
    });
  });

  it("does not force navigation after unmount", () => {
    vi.stubGlobal("window", { history: { state: { idx: 1 } } });

    renderRoute();
    routeState.effectCleanups.forEach((cleanup) => cleanup());
    routeState.editProps?.onSaved(task({ title: "Новое название" }));

    expect(routeState.navigate).not.toHaveBeenCalled();
  });

  it("edits a virtual occurrence through the occurrence target", () => {
    vi.stubGlobal("window", { history: { state: {} } });
    routeState.params = { seriesId: "7", occurrenceOn: "2026-11-06" };
    const virtualTask = task({
      id: null,
      series_id: 7,
      occurrence_on: "2026-11-06",
      is_virtual: true,
    });
    routeState.task = {
      isPending: false,
      data: virtualTask,
      error: null,
      refetch: vi.fn(),
    };

    const html = renderToStaticMarkup(createElement(TaskOccurrenceEdit));

    expect(html).toContain("EDIT_VIEW");
    expect(routeState.taskArgs).toEqual([
      { kind: "occurrence", seriesId: 7, occurrenceOn: "2026-11-06" },
      true,
    ]);

    routeState.editProps?.onSaved(task({ title: "Новое" }));

    expect(routeState.navigate).toHaveBeenCalledWith(
      "/tasks/series/7/occurrences/2026-11-06",
      { replace: true },
    );
  });
});
