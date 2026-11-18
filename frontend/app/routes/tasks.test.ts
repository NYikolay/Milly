import { createElement } from "react";
import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TaskTarget } from "~/lib/tasks/task-target";

interface RouteTask {
  id: number | null;
  series_id: number | null;
  occurrence_on?: string;
  due_at: string;
  completed_at: string | null;
}

interface ToggleVariables {
  target: TaskTarget;
  nextCompleted: boolean;
}

const taskToasts = vi.hoisted(() => ({
  showTaskPastDueToast: vi.fn(),
}));

vi.mock("~/lib/tasks/task-toasts", () => taskToasts);

const routeState = vi.hoisted(() => ({
  overview: undefined as
    | {
        isPending: boolean;
        isError: boolean;
        data:
          | {
              tasks: { title: string }[];
              progress: {
                total: number;
                completed: number;
                remaining: number;
              };
            }
          | undefined;
      }
    | undefined,
  toggle: {
    isPending: false,
    isError: false,
    variables: undefined as ToggleVariables | undefined,
    mutate: (_variables: ToggleVariables): void => {},
    reset: vi.fn(),
  },
  navigate: vi.fn(),
  pendingTaskKey: undefined as string | null | undefined,
  onOpenTask: undefined as ((task: RouteTask) => void) | undefined,
  onToggleTask: undefined as
    | ((task: RouteTask, nextCompleted: boolean) => void)
    | undefined,
  onVoice: undefined as (() => void) | undefined,
  voiceOpen: undefined as boolean | undefined,
}));

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: () => ({ data: [] }),
}));

vi.mock("react-router", () => ({
  useNavigate: () => routeState.navigate,
}));

vi.mock("~/hooks/use-today-tasks", () => ({
  useTodayTasksData: () => routeState.overview,
  useToggleTaskCompletion: () => routeState.toggle,
}));

vi.mock("~/hooks/use-bottom-navigation", () => ({
  useBottomNavigation: () => () => undefined,
}));

vi.mock("~/hooks/use-task-segment-navigation", () => ({
  useTaskSegmentNavigation: () => () => undefined,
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

vi.mock("~/components/tasks/today/today-tasks-view", () => ({
  TodayTasksView: ({
    tasks,
    progress,
    emptyContent,
    onOpenTask,
    onToggleTask,
    pendingTaskKey,
  }: {
    tasks: { title: string }[];
    progress: { total: number };
    emptyContent?: ReactElement | null;
    onOpenTask: (task: RouteTask) => void;
    onToggleTask: (task: RouteTask, nextCompleted: boolean) => void;
    pendingTaskKey: string | null;
  }) => {
    routeState.onOpenTask = onOpenTask;
    routeState.onToggleTask = onToggleTask;
    routeState.pendingTaskKey = pendingTaskKey;

    return createElement(
      "div",
      null,
      `VIEW:${tasks.map((task) => task.title).join(",")}`,
      progress.total === 0 ? emptyContent : null,
    );
  },
}));

vi.mock("~/components/tasks/today/today-tasks-error", () => ({
  TodayTasksError: () => createElement("div", null, "ERROR"),
}));

vi.mock("~/components/tasks/today/today-tasks-skeleton", () => ({
  TodayTasksSkeleton: () => createElement("div", null, "SKELETON"),
}));

vi.mock("~/components/home/bottom-navigation-dock", () => ({
  BottomNavigationDock: () => null,
}));

vi.mock("~/components/tasks/quick-add/quick-add-composer", () => ({
  QuickAddComposer: ({ onVoice }: { onVoice: () => void }) => {
    routeState.onVoice = onVoice;
    return createElement("div", null, "COMPOSER");
  },
}));

vi.mock("~/components/voice/voice-recorder-sheet", () => ({
  VoiceRecorderSheet: ({ open }: { open: boolean }) => {
    routeState.voiceOpen = open;
    return null;
  },
}));

import Tasks from "./tasks";

function renderTasks(): string {
  return renderToStaticMarkup(createElement(Tasks));
}

function task(overrides: Partial<RouteTask> = {}): RouteTask {
  return {
    id: 7,
    series_id: null,
    due_at: "2026-11-07T08:00:00.000Z",
    completed_at: "2026-11-07T09:00:00.000Z",
    ...overrides,
  };
}

function virtualTask(overrides: Partial<RouteTask> = {}): RouteTask {
  return task({
    id: null,
    series_id: 7,
    occurrence_on: "2026-11-06",
    completed_at: null,
    ...overrides,
  });
}

describe("Tasks route overview state", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-08T12:00:00Z"));
    routeState.navigate.mockClear();
    routeState.pendingTaskKey = undefined;
    routeState.onOpenTask = undefined;
    routeState.onToggleTask = undefined;
    routeState.onVoice = undefined;
    routeState.voiceOpen = undefined;
    routeState.toggle.isPending = false;
    routeState.toggle.variables = undefined;
    routeState.toggle.mutate = vi.fn();
    routeState.toggle.reset = vi.fn();
    taskToasts.showTaskPastDueToast.mockClear();
    routeState.overview = {
      isPending: false,
      isError: false,
      data: {
        tasks: [{ title: "Плановая задача" }],
        progress: { total: 1, completed: 0, remaining: 1 },
      },
    };
  });

  it("keeps cached tasks visible when a background refetch fails", () => {
    routeState.overview = {
      isPending: false,
      isError: true,
      data: {
        tasks: [{ title: "Плановая задача" }],
        progress: { total: 1, completed: 0, remaining: 1 },
      },
    };

    const html = renderTasks();

    expect(html).toContain("VIEW:Плановая задача");
    expect(html).not.toContain("ERROR");
  });

  it("renders the quick-add composer only on an empty day", () => {
    expect(renderTasks()).not.toContain("COMPOSER");

    routeState.overview = {
      isPending: false,
      isError: false,
      data: {
        tasks: [],
        progress: { total: 0, completed: 0, remaining: 0 },
      },
    };

    expect(renderTasks()).toContain("COMPOSER");
  });

  it("passes the voice action to the recorder sheet", () => {
    routeState.overview = {
      isPending: false,
      isError: false,
      data: {
        tasks: [],
        progress: { total: 0, completed: 0, remaining: 0 },
      },
    };

    renderTasks();

    expect(routeState.onVoice).toBeTypeOf("function");
    expect(routeState.voiceOpen).toBe(false);
  });

  it("shows the full error when a request fails without cached data", () => {
    routeState.overview = {
      isPending: false,
      isError: true,
      data: undefined,
    };

    expect(renderTasks()).toContain("ERROR");
  });

  it("shows the skeleton while the first request is pending", () => {
    routeState.overview = {
      isPending: true,
      isError: false,
      data: undefined,
    };

    expect(renderTasks()).toContain("SKELETON");
  });

  it("navigates to a persisted task detail from a row", () => {
    renderTasks();
    routeState.onOpenTask?.(task());

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/7");
  });

  it("navigates to a virtual occurrence from a row", () => {
    renderTasks();
    routeState.onOpenTask?.(virtualTask());

    expect(routeState.navigate).toHaveBeenCalledWith(
      "/tasks/series/7/occurrences/2026-11-06",
    );
  });

  it("completes a virtual occurrence through the occurrence target", () => {
    renderTasks();

    routeState.onToggleTask?.(virtualTask(), true);

    expect(routeState.toggle.mutate).toHaveBeenCalledWith({
      target: {
        kind: "occurrence",
        seriesId: 7,
        occurrenceOn: "2026-11-06",
      },
      nextCompleted: true,
    });
  });

  it("completes a persisted task through a task target", () => {
    renderTasks();

    routeState.onToggleTask?.(
      task({
        due_at: "2026-11-08T13:00:00.000Z",
        completed_at: null,
      }),
      true,
    );

    expect(routeState.toggle.mutate).toHaveBeenCalledWith({
      target: { kind: "task", taskId: 7 },
      nextCompleted: true,
    });
  });

  it("shows the past-due toast instead of reactivating a completed one-off task due yesterday", () => {
    renderTasks();

    routeState.onToggleTask?.(task(), false);

    expect(taskToasts.showTaskPastDueToast).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.reset).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("shows the past-due toast instead of reactivating a completed series task due yesterday", () => {
    renderTasks();

    routeState.onToggleTask?.(task({ series_id: 42 }), false);

    expect(taskToasts.showTaskPastDueToast).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.reset).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("sends reactivation of a completed task due later today", () => {
    renderTasks();

    routeState.onToggleTask?.(
      task({
        due_at: "2026-11-08T13:00:00.000Z",
        completed_at: "2026-11-08T11:00:00.000Z",
      }),
      false,
    );

    expect(taskToasts.showTaskPastDueToast).not.toHaveBeenCalled();
    expect(routeState.toggle.mutate).toHaveBeenCalledWith({
      target: { kind: "task", taskId: 7 },
      nextCompleted: false,
    });
  });

  it("does not uncomplete a virtual occurrence", () => {
    renderTasks();

    routeState.onToggleTask?.(
      virtualTask({
        due_at: "2026-11-08T13:00:00.000Z",
        completed_at: "2026-11-08T11:00:00.000Z",
      }),
      false,
    );

    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("passes the pending task key from the mutation target", () => {
    routeState.toggle.isPending = true;
    routeState.toggle.variables = {
      target: {
        kind: "occurrence",
        seriesId: 7,
        occurrenceOn: "2026-11-06",
      },
      nextCompleted: true,
    };

    renderTasks();

    expect(routeState.pendingTaskKey).toBe("occurrence:7:2026-11-06");
  });

  it("passes null while the mutation is not pending", () => {
    routeState.toggle.variables = {
      target: { kind: "task", taskId: 7 },
      nextCompleted: true,
    };

    renderTasks();

    expect(routeState.pendingTaskKey).toBeNull();
  });

  afterEach(() => {
    vi.useRealTimers();
  });
});
