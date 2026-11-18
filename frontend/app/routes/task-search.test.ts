import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TaskTarget } from "~/lib/tasks/task-target";

interface RouteTask {
  id: number | null;
  series_id: number | null;
  occurrence_on?: string;
  due_date: string;
  due_at: string;
  completed_at: string | null;
}

interface SearchItem {
  id: number | null;
  series_id: number | null;
  due_date: string;
  due_at: string;
  completed_at: string | null;
  title: string;
  labels: { id: number; name: string }[];
}

interface SearchPage {
  items: SearchItem[];
  next_cursor: string | null;
}

interface SearchResultState {
  data:
    | {
        pages: SearchPage[];
        pageParams: (string | null)[];
      }
    | undefined;
  isPending: boolean;
  isError: boolean;
  isFetchingNextPage: boolean;
  isFetchNextPageError: boolean;
  isPlaceholderData: boolean;
  hasNextPage: boolean;
  fetchNextPage: () => void;
  refetch: () => void;
}

interface SearchResultsCapture {
  groups: { date: string; tasks: SearchItem[] }[];
  expandedDates: ReadonlySet<string>;
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  isFetchNextPageError: boolean;
  isPlaceholderData: boolean;
  canLoadMore: boolean;
  completionError: string | null;
  pendingTaskKey: string | null;
  onLoadMore: () => void;
  onRetryNextPage: () => void;
  onToggleDay: (date: string) => void;
  onToggleTask: (task: RouteTask, nextCompleted: boolean) => void;
  onOpenTask: (task: RouteTask) => void;
}

interface QuickCalendarCapture {
  today: string;
  selectedDate: string | null;
  onSelectDate: (date: string) => void;
  onOpenCalendar: () => void;
}

interface ToggleVariables {
  target: TaskTarget;
  nextCompleted: boolean;
}

const taskToasts = vi.hoisted(() => ({
  showTaskPastDueToast: vi.fn(),
}));

vi.mock("~/lib/tasks/task-toasts", () => taskToasts);

const telegramHaptics = vi.hoisted(() => ({
  selection: vi.fn(),
  impact: vi.fn(),
}));

const routeState = vi.hoisted(() => ({
  search: undefined as SearchResultState | undefined,
  toggle: {
    isPending: false,
    isError: false,
    variables: undefined as ToggleVariables | undefined,
    mutate: (_variables: ToggleVariables): void => {},
    reset: vi.fn(),
  },
  hookArgs: {
    search: undefined as unknown[] | undefined,
    toggle: undefined as unknown[] | undefined,
  },
  navigate: vi.fn(),
  pendingTaskKey: undefined as string | null | undefined,
  searchResults: undefined as SearchResultsCapture | undefined,
  quickCalendar: undefined as QuickCalendarCapture | undefined,
  onOpenTask: undefined as ((task: RouteTask) => void) | undefined,
  onToggleTask: undefined as
    | ((task: RouteTask, nextCompleted: boolean) => void)
    | undefined,
}));

vi.mock("@tanstack/react-query", () => ({
  queryOptions: (options: unknown) => options,
  useQuery: () => ({
    data: [],
    isPending: false,
    isError: false,
    refetch: () => undefined,
  }),
}));

vi.mock("react-router", () => ({
  useNavigate: () => routeState.navigate,
}));

vi.mock("~/hooks/use-search-tasks", () => ({
  useSearchTasksData: (...args: unknown[]) => {
    routeState.hookArgs.search = args;
    return routeState.search;
  },
  useToggleSearchTaskCompletion: (...args: unknown[]) => {
    routeState.hookArgs.toggle = args;
    return routeState.toggle;
  },
}));

vi.mock("~/lib/labels/labels-api", () => ({
  fetchLabels: vi.fn(async () => []),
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
    haptics: telegramHaptics,
  }),
}));

vi.mock("~/components/tasks/task-segments", () => ({
  TaskSegments: ({ value }: { value: string }) =>
    createElement("div", null, `SEGMENTS:${value}`),
}));

vi.mock("~/components/tasks/search/quick-calendar", () => ({
  QuickCalendar: (props: QuickCalendarCapture) => {
    routeState.quickCalendar = props;
    return createElement("div", null, "QUICK_CALENDAR");
  },
}));

vi.mock("~/components/tasks/search/search-filter-bar", () => ({
  SearchFilterBar: (props: Record<string, unknown>) =>
    createElement("div", { "data-filter-bar": JSON.stringify(props) }),
}));

vi.mock("~/components/tasks/search/filters/search-filters-sheet", () => ({
  SearchFiltersSheet: ({ state }: { state: { step: string | null } }) =>
    createElement("div", null, `SHEET:${state.step ?? "none"}`),
}));

vi.mock(
  "~/components/tasks/search/search-results",
  async (): Promise<{
    SearchResults: (props: SearchResultsCapture) => unknown;
  }> => {
    const { formatSearchDayLabel } = await import("~/lib/tasks/date-time");

    return {
      SearchResults: (props: SearchResultsCapture) => {
        routeState.searchResults = props;
        routeState.onOpenTask = props.onOpenTask;
        routeState.onToggleTask = props.onToggleTask;
        routeState.pendingTaskKey = props.pendingTaskKey;

        return createElement(
          "div",
          null,
          props.groups.map((group) =>
            createElement(
              "section",
              { key: group.date },
              `${formatSearchDayLabel(group.date)}:${group.tasks
                .map((task) => task.title)
                .join(",")}`,
            ),
          ),
          props.completionError
            ? createElement("p", null, props.completionError)
            : null,
        );
      },
    };
  },
);

vi.mock("~/components/tasks/search/search-tasks-skeleton", () => ({
  SearchTasksSkeleton: () => createElement("div", null, "SKELETON"),
}));

vi.mock("~/components/tasks/search/search-tasks-error", () => ({
  SearchTasksError: () => createElement("div", null, "ERROR"),
}));

vi.mock("~/components/tasks/today/add-task-button", () => ({
  AddTaskButton: () => null,
}));

vi.mock("~/components/home/bottom-navigation-dock", () => ({
  BottomNavigationDock: () => null,
}));

import { formatSearchDayLabel, formatZonedToday } from "~/lib/tasks/date-time";
import { createDefaultSearchFilters } from "~/lib/tasks/search-filters";

import TaskSearch, { loader } from "./task-search";

function render(activeFilterPreview = false): string {
  return renderToStaticMarkup(
    createElement(TaskSearch, {
      loaderData: { activeFilterPreview },
    } as never),
  );
}

function dayOffset(days: number): string {
  return formatZonedToday(new Date(Date.now() + days * 86_400_000), "UTC");
}

function currentToday(): string {
  return dayOffset(0);
}

interface FilterBarProps {
  activeFilterCount: number;
  activeLabels: boolean;
  activePriority: boolean;
  activeProject: boolean;
  activeRecurrence: boolean;
  activeStatus: boolean;
}

function getFilterBarProps(html: string): FilterBarProps {
  const match = /data-filter-bar="([^"]*)"/.exec(html);

  if (!match) {
    throw new Error("SearchFilterBar props were not rendered");
  }

  return JSON.parse(match[1].replaceAll("&quot;", '"')) as FilterBarProps;
}

function task(overrides: Partial<RouteTask> = {}): RouteTask {
  return {
    id: 7,
    series_id: null,
    due_date: currentToday(),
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

function searchItem(overrides: Partial<SearchItem> = {}): SearchItem {
  return {
    id: 1,
    series_id: null,
    due_date: currentToday(),
    due_at: "2026-11-08T13:00:00.000Z",
    completed_at: null,
    title: "Плановая задача",
    labels: [],
    ...overrides,
  };
}

function defaultSearchState(): SearchResultState {
  return {
    data: {
      pages: [
        {
          items: [searchItem()],
          next_cursor: "p2",
        },
        {
          items: [
            searchItem({
              id: 2,
              title: "Завтрашняя задача",
              due_date: dayOffset(1),
              due_at: "2026-11-09T13:00:00.000Z",
            }),
          ],
          next_cursor: null,
        },
      ],
      pageParams: [null, "p2"],
    },
    isPending: false,
    isError: false,
    isFetchingNextPage: false,
    isFetchNextPageError: false,
    isPlaceholderData: false,
    hasNextPage: true,
    fetchNextPage: vi.fn(),
    refetch: vi.fn(),
  };
}

describe("TaskSearch route", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-08T12:00:00Z"));
    routeState.search = defaultSearchState();
    routeState.toggle.isPending = false;
    routeState.toggle.isError = false;
    routeState.toggle.variables = undefined;
    routeState.toggle.mutate = vi.fn();
    routeState.toggle.reset = vi.fn();
    routeState.hookArgs.search = undefined;
    routeState.hookArgs.toggle = undefined;
    routeState.navigate.mockClear();
    routeState.pendingTaskKey = undefined;
    routeState.searchResults = undefined;
    routeState.quickCalendar = undefined;
    routeState.onOpenTask = undefined;
    routeState.onToggleTask = undefined;
    taskToasts.showTaskPastDueToast.mockClear();
    telegramHaptics.selection.mockClear();
    telegramHaptics.impact.mockClear();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders the search composition with default filters", () => {
    const html = render();

    expect(html).toContain("SEGMENTS:search");
    expect(html).toContain(
      `${formatSearchDayLabel(currentToday())}:Плановая задача`,
    );
    expect(html).toContain(
      `${formatSearchDayLabel(dayOffset(1))}:Завтрашняя задача`,
    );
    expect(getFilterBarProps(html)).toEqual({
      activeFilterCount: 0,
      activeLabels: false,
      activePriority: false,
      activeProject: false,
      activeRecurrence: false,
      activeStatus: false,
    });
    expect(html).toContain("SHEET:none");
    expect(routeState.hookArgs.search).toEqual([
      "UTC",
      "",
      createDefaultSearchFilters(),
    ]);
    expect(routeState.hookArgs.toggle).toEqual([
      "UTC",
      "",
      createDefaultSearchFilters(),
    ]);
  });

  it("passes today and the applied date to the quick calendar", () => {
    const html = render();

    expect(html).toContain("QUICK_CALENDAR");
    expect(routeState.quickCalendar?.today).toBe(currentToday());
    expect(routeState.quickCalendar?.selectedDate).toBeNull();
  });

  it("applies a date from the quick calendar with a selection haptic", () => {
    render();

    routeState.quickCalendar?.onSelectDate("2026-11-20");
    expect(telegramHaptics.selection).toHaveBeenCalledTimes(1);
  });

  it("opens the date filter from the quick calendar", () => {
    render();

    routeState.quickCalendar?.onOpenCalendar();
    expect(telegramHaptics.selection).toHaveBeenCalledTimes(1);
  });

  it("flattens pages and groups by day", () => {
    const html = render();
    const todayLabel = formatSearchDayLabel(currentToday());
    const tomorrowLabel = formatSearchDayLabel(dayOffset(1));

    expect(html).toContain(todayLabel);
    expect(html).toContain(tomorrowLabel);
    expect(html.indexOf(todayLabel)).toBeLessThan(html.indexOf(tomorrowLabel));
  });

  it("toggles a day and calls selection haptic", () => {
    render();
    expect(routeState.searchResults?.expandedDates.size).toBe(0);

    routeState.searchResults?.onToggleDay(currentToday());
    routeState.searchResults?.onToggleDay(currentToday());

    expect(telegramHaptics.selection).toHaveBeenCalledTimes(2);
  });

  it("blocks next-page loading while placeholder data is shown", () => {
    routeState.search = {
      ...defaultSearchState(),
      isPlaceholderData: true,
    };

    render();

    expect(routeState.searchResults?.canLoadMore).toBe(false);
    expect(routeState.searchResults?.isPlaceholderData).toBe(true);
  });

  it("uses fetchNextPage for next-page retry", () => {
    render();
    routeState.searchResults?.onRetryNextPage();

    expect(routeState.search?.fetchNextPage).toHaveBeenCalledTimes(1);
    expect(routeState.search?.refetch).not.toHaveBeenCalled();
  });

  it("guards onLoadMore with canLoadMore", () => {
    routeState.search = {
      ...defaultSearchState(),
      isFetchingNextPage: true,
    };

    render();
    routeState.searchResults?.onLoadMore();

    expect(routeState.search?.fetchNextPage).not.toHaveBeenCalled();
  });

  it("loads the next page when canLoadMore is true", () => {
    render();

    expect(routeState.searchResults?.canLoadMore).toBe(true);
    routeState.searchResults?.onLoadMore();

    expect(routeState.search?.fetchNextPage).toHaveBeenCalledTimes(1);
  });

  it("shows the skeleton while the first request is pending", () => {
    routeState.search = {
      ...defaultSearchState(),
      data: undefined,
      isPending: true,
    };

    const html = render();

    expect(html).toContain("SKELETON");
    expect(html).toContain("SEGMENTS:search");
    expect(getFilterBarProps(html).activeFilterCount).toBe(0);
    expect(html).toContain("SHEET:none");
  });

  it("shows the error when a request fails without cached data", () => {
    routeState.search = {
      ...defaultSearchState(),
      data: undefined,
      isPending: false,
      isError: true,
    };

    const html = render();

    expect(html).toContain("ERROR");
    expect(html).toContain("SEGMENTS:search");
    expect(getFilterBarProps(html).activeFilterCount).toBe(0);
    expect(html).toContain("SHEET:none");
  });

  it("passes the completion error to the results", () => {
    routeState.toggle.isError = true;
    routeState.toggle.variables = {
      target: { kind: "task", taskId: 1 },
      nextCompleted: true,
    };

    expect(render()).toContain(
      "Не удалось обновить задачу. Попробуйте ещё раз.",
    );
  });

  it("shows the active project filter in preview mode", () => {
    const filterBar = getFilterBarProps(render(true));

    expect(filterBar).toEqual({
      activeFilterCount: 1,
      activeLabels: false,
      activePriority: false,
      activeProject: true,
      activeRecurrence: false,
      activeStatus: false,
    });
  });

  it("navigates to a persisted task detail from a row", () => {
    render();
    routeState.onOpenTask?.(task());

    expect(routeState.navigate).toHaveBeenCalledWith("/tasks/7");
  });

  it("navigates to a virtual occurrence from a row", () => {
    render();
    routeState.onOpenTask?.(virtualTask());

    expect(routeState.navigate).toHaveBeenCalledWith(
      "/tasks/series/7/occurrences/2026-11-06",
    );
  });

  it("completes a virtual occurrence through the occurrence target", () => {
    render();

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

  it("shows the past-due toast instead of reactivating a completed one-off task due yesterday", () => {
    render();

    routeState.onToggleTask?.(task(), false);

    expect(taskToasts.showTaskPastDueToast).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.reset).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("shows the past-due toast instead of reactivating a completed series task due yesterday", () => {
    render();

    routeState.onToggleTask?.(task({ series_id: 42 }), false);

    expect(taskToasts.showTaskPastDueToast).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.reset).toHaveBeenCalledTimes(1);
    expect(routeState.toggle.mutate).not.toHaveBeenCalled();
  });

  it("sends reactivation of a completed task due later today", () => {
    render();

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
    render();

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
      target: { kind: "task", taskId: 1 },
      nextCompleted: true,
    };

    render();

    expect(routeState.pendingTaskKey).toBe("task:1");
  });

  it("passes null while the mutation is not pending", () => {
    routeState.toggle.variables = {
      target: {
        kind: "occurrence",
        seriesId: 7,
        occurrenceOn: "2026-11-06",
      },
      nextCompleted: true,
    };

    render();

    expect(routeState.pendingTaskKey).toBeNull();
  });
});

describe("TaskSearch loader", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  function load(url: string) {
    return loader({ request: new Request(url) } as never);
  }

  it("enables the filter preview in dev with the state param", () => {
    vi.stubEnv("DEV", true);

    expect(load("http://localhost/tasks/search?state=filter")).toEqual({
      activeFilterPreview: true,
    });
    expect(load("http://localhost/tasks/search")).toEqual({
      activeFilterPreview: false,
    });
  });

  it("keeps the filter preview off outside dev", () => {
    vi.stubEnv("DEV", false);

    expect(load("http://localhost/tasks/search?state=filter")).toEqual({
      activeFilterPreview: false,
    });
  });
});
