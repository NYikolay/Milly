import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ProjectResponse } from "~/lib/projects/types";
import type { TaskResponse } from "~/lib/tasks/types";

import { SearchResults } from "./search-results";

const TODAY = "2026-11-16";
const TIME_ZONE = "Europe/Moscow";
const NOW = new Date("2026-11-16T07:00:00.000Z");

const SENTINEL = /aria-hidden="true"[^>]*class="h-px w-full"/;

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 1,
    series_id: null,
    project_id: null,
    title: "Задача",
    description: null,
    priority: "neither",
    due_date: TODAY,
    due_time: "11:00:00",
    all_day: false,
    timezone: "Europe/Moscow",
    due_at: "2026-11-16T08:00:00.000Z",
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
    created_at: "2026-11-16T07:00:00.000Z",
    updated_at: "2026-11-16T07:00:00.000Z",
    ...overrides,
  };
}

function tasks(count: number, startId = 1, date = TODAY): TaskResponse[] {
  return Array.from({ length: count }, (_, index) =>
    task({
      id: startId + index,
      title: `Задача ${startId + index}`,
      due_date: date,
      due_at: `${date}T08:00:00.000Z`,
    }),
  );
}

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 10,
    name: "запуск сайта",
    description: null,
    icon: "book",
    color: { id: 1, slug: "green", name: "Зелёный", hex: "#16A34A" },
    progress: { total: 0, completed: 0, remaining: 0 },
    archived_at: null,
    created_at: "2026-10-01T07:00:00.000Z",
    updated_at: "2026-10-01T07:00:00.000Z",
    ...overrides,
  };
}

function render(
  overrides: Partial<Parameters<typeof SearchResults>[0]> = {},
): string {
  return renderToStaticMarkup(
    createElement(SearchResults, {
      groups: [],
      projects: [],
      timeZone: TIME_ZONE,
      now: NOW,
      pendingTaskKey: null,
      completionError: null,
      expandedDates: new Set<string>(),
      hasNextPage: false,
      isFetchingNextPage: false,
      isFetchNextPageError: false,
      isPlaceholderData: false,
      canLoadMore: false,
      onLoadMore: () => {},
      onRetryNextPage: () => {},
      onToggleDay: () => {},
      onToggleTask: () => {},
      onOpenTask: () => {},
      ...overrides,
    }),
  );
}

function countCheckboxes(html: string): number {
  return html.match(/role="checkbox"/g)?.length ?? 0;
}

describe("SearchResults", () => {
  it("renders one section per day in order", () => {
    const html = render({
      groups: [
        { date: "2026-11-16", tasks: [task({ id: 1 })] },
        { date: "2026-11-17", tasks: [task({ id: 2 })] },
        { date: "2026-11-18", tasks: [task({ id: 3 })] },
      ],
    });

    expect(html.indexOf("Задачи на 16.11.2026")).toBeLessThan(
      html.indexOf("Задачи на 17.11.2026"),
    );
    expect(html.indexOf("Задачи на 17.11.2026")).toBeLessThan(
      html.indexOf("Задачи на 18.11.2026"),
    );
  });

  it("separates day blocks with a 15px gap", () => {
    const html = render({
      groups: [
        { date: "2026-11-18", tasks: tasks(1, 1, "2026-11-18") },
        { date: "2026-11-19", tasks: tasks(1, 2, "2026-11-19") },
      ],
    });
    const wrapper = html.indexOf('class="flex flex-col gap-[15px]"');
    const firstDay = html.indexOf("18.11.2026");
    const secondDay = html.indexOf("19.11.2026");

    expect(wrapper).toBeGreaterThan(-1);
    expect(firstDay).toBeGreaterThan(wrapper);
    expect(secondDay).toBeGreaterThan(firstDay);
    expect(html).toContain("pt-[15px]");
  });

  it("shows the numeric date title for a day", () => {
    expect(
      render({ groups: [{ date: "2026-11-16", tasks: [task({ id: 1 })] }] }),
    ).toContain("Задачи на 16.11.2026");
  });

  it("shows the empty card only after the last page", () => {
    expect(render({ groups: [], hasNextPage: true })).not.toContain(
      "К сожалению задач не найдено",
    );
    expect(
      render({ groups: [], hasNextPage: false, isFetchingNextPage: true }),
    ).not.toContain("К сожалению задач не найдено");
    expect(render({ groups: [], hasNextPage: false })).toContain(
      "К сожалению задач не найдено",
    );
  });

  it("shows the loading state instead of the empty card for placeholder data", () => {
    const html = render({
      groups: [],
      hasNextPage: false,
      isPlaceholderData: true,
    });

    expect(html).not.toContain("К сожалению задач не найдено");
    expect(html).toContain('role="status"');
    expect(html).toContain('aria-label="Загружаем задачи"');
  });

  it("keeps loaded groups when the next page fails", () => {
    const html = render({
      groups: [{ date: "2026-11-16", tasks: [task({ id: 1 })] }],
      hasNextPage: true,
      isFetchNextPageError: true,
    });

    expect(html).toContain("Задача");
    expect(html).toContain("Не удалось загрузить ещё задачи");
  });

  it("passes expanded dates to the matching day only", () => {
    const html = render({
      groups: [
        { date: "2026-11-16", tasks: tasks(5, 1) },
        { date: "2026-11-17", tasks: tasks(5, 10) },
      ],
      expandedDates: new Set(["2026-11-16"]),
    });
    const secondDayIndex = html.indexOf("Задачи на 17.11.2026");
    const firstDay = html.slice(0, secondDayIndex);
    const secondDay = html.slice(secondDayIndex);

    expect(countCheckboxes(firstDay)).toBe(5);
    expect(firstDay).toContain("Свернуть");
    expect(firstDay).not.toContain("Посмотреть все");
    expect(countCheckboxes(secondDay)).toBe(4);
    expect(secondDay).toContain("Посмотреть все (5)");
    expect(secondDay).not.toContain("Свернуть");
  });

  it("renders the day heading, task row and resolved project", () => {
    const html = render({
      groups: [
        {
          date: TODAY,
          tasks: [
            task({ id: 1, project_id: 10, title: "Обсудить макет" }),
          ],
        },
      ],
      projects: [project()],
    });

    expect(html).toContain("Задачи на 16.11.2026");
    expect(html).toContain("Обсудить макет");
    expect(html).toContain("запуск сайта");
    expect(html).toContain('role="checkbox"');
    expect(html).toContain("· 11:00");
    expect(html).toContain("rounded-[28px] bg-app-card px-[15px] py-[5px]");
  });

  it("renders the completion error as an alert above the results", () => {
    const error = "Не удалось обновить задачу. Попробуйте ещё раз.";
    const html = render({
      groups: [{ date: TODAY, tasks: [task({ id: 1 })] }],
      completionError: error,
    });

    expect(html).toContain('role="alert"');
    expect(html).toContain(error);
    expect(html).toContain(
      "px-[15px] text-[13px] leading-[1.4] text-app-destructive",
    );
    expect(html.indexOf(error)).toBeLessThan(
      html.indexOf("Задачи на 16.11.2026"),
    );
  });

  it("falls back to the no-project row when the project is missing", () => {
    const html = render({
      groups: [
        {
          date: TODAY,
          tasks: [
            task({ id: 1, project_id: 10, title: "Обсудить макет" }),
          ],
        },
      ],
      projects: [],
    });

    expect(html).toContain("Без проекта");
    expect(html).toContain("no-project.svg");
    expect(html).not.toContain("file.svg");
  });

  it("renders the due time as destructive for an overdue task", () => {
    const html = render({
      groups: [
        {
          date: TODAY,
          tasks: [task({ id: 1, due_at: "2026-11-16T06:00:00.000Z" })],
        },
      ],
    });

    expect(html).toContain('text-app-destructive">· 09:00');
  });

  it("renders a row that opens the task detail", () => {
    const html = render({
      groups: [
        { date: TODAY, tasks: [task({ id: 7, title: "Открыть меня" })] },
      ],
    });

    expect(html).toContain('aria-label="Открыть задачу: Открыть меня"');
  });

  it("marks a virtual occurrence pending by its task key", () => {
    const html = render({
      groups: [
        {
          date: TODAY,
          tasks: [
            task({
              id: null,
              series_id: 7,
              occurrence_on: TODAY,
              title: "Виртуальная",
            }),
            task({ id: 2, title: "Обычная" }),
          ],
        },
      ],
      pendingTaskKey: `occurrence:7:${TODAY}`,
    });

    expect(html.match(/aria-busy="true"/g)?.length).toBe(1);
    expect(countCheckboxes(html)).toBe(2);
  });

  it("renders an all-day task without a time", () => {
    const html = render({
      groups: [{ date: TODAY, tasks: [task({ id: 1, all_day: true })] }],
    });

    expect(html).toContain("· Весь день");
    expect(html).not.toContain("· 11:00");
  });

  it("renders the load-more sentinel when a next page exists", () => {
    const html = render({
      groups: [{ date: TODAY, tasks: [task({ id: 1 })] }],
      hasNextPage: true,
    });

    expect(SENTINEL.test(html)).toBe(true);
  });

  it("does not render the sentinel when there is no next page", () => {
    const html = render({
      groups: [{ date: TODAY, tasks: [task({ id: 1 })] }],
      hasNextPage: false,
      canLoadMore: true,
    });

    expect(SENTINEL.test(html)).toBe(false);
  });

  it("keeps the sentinel while the next page loads or fails", () => {
    const loading = render({
      groups: [{ date: TODAY, tasks: [task({ id: 1 })] }],
      hasNextPage: true,
      isFetchingNextPage: true,
      canLoadMore: true,
    });

    expect(SENTINEL.test(loading)).toBe(true);

    const failed = render({
      groups: [{ date: TODAY, tasks: [task({ id: 1 })] }],
      hasNextPage: true,
      isFetchNextPageError: true,
      canLoadMore: false,
    });

    expect(SENTINEL.test(failed)).toBe(true);
    expect(failed).toContain("Не удалось загрузить ещё задачи");
  });
});
