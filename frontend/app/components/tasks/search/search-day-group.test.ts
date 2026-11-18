import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TaskResponse } from "~/lib/tasks/types";

import { SearchDayGroup } from "./search-day-group";

const TODAY = "2026-11-16";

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

function tasks(count: number, date: string): TaskResponse[] {
  return Array.from({ length: count }, (_, index) =>
    task({
      id: index + 1,
      title: `Задача ${index + 1}`,
      due_date: date,
      due_at: `${date}T08:00:00.000Z`,
    }),
  );
}

function render(
  count: number,
  expanded = false,
  date = TODAY,
): string {
  return renderToStaticMarkup(
    createElement(SearchDayGroup, {
      group: { date, tasks: tasks(count, date) },
      projectsById: new Map(),
      timeZone: "Europe/Moscow",
      now: new Date("2026-11-16T07:00:00.000Z"),
      pendingTaskKey: null,
      expanded,
      onToggleExpanded: () => {},
      onToggleTask: () => {},
      onOpenTask: () => {},
    }),
  );
}

function countCheckboxes(html: string): number {
  return html.match(/role="checkbox"/g)?.length ?? 0;
}

describe("SearchDayGroup", () => {
  it("shows four tasks and a show-all control when a day has more", () => {
    const html = render(5);

    expect(countCheckboxes(html)).toBe(4);
    expect(html).toContain("Посмотреть все (5)");
    expect(html).not.toContain("Свернуть");
  });

  it("renders every task and a collapse control when expanded", () => {
    const html = render(5, true);

    expect(countCheckboxes(html)).toBe(5);
    expect(html).toContain("Свернуть");
    expect(html).not.toContain("Посмотреть все");
    expect(html).toContain('aria-expanded="true"');
    expect(html).toContain('type="button"');
  });

  it("renders no controls for four or fewer tasks", () => {
    expect(render(4)).not.toContain("Посмотреть все");
    expect(render(4, true)).not.toContain("Свернуть");
  });

  it("places the show-all control above the day list", () => {
    const html = render(5);

    expect(html.indexOf("Посмотреть все (5)")).toBeLessThan(
      html.indexOf('id="search-day-2026-11-16-list"'),
    );
    expect(html).not.toContain("Свернуть");
  });

  it("puts the collapse control after the last task inside the card", () => {
    const html = render(5, true);
    const listStart = html.indexOf('id="search-day-2026-11-16-list"');
    const lastTask = html.lastIndexOf("Задача 5");
    const collapse = html.indexOf("Свернуть");

    expect(listStart).toBeLessThan(lastTask);
    expect(lastTask).toBeLessThan(collapse);
    expect(html).not.toContain("Посмотреть все");
    expect(html).toContain("flex justify-center pb-[15px]");
    expect(html).toContain("overflow-hidden");
  });

  it("labels each day with its numeric date", () => {
    expect(render(1, false, "2026-11-16")).toContain("Задачи на 16.11.2026");
    expect(render(1, false, "2026-11-17")).toContain("Задачи на 17.11.2026");
    expect(render(1, false, "2026-11-18")).toContain("Задачи на 18.11.2026");
  });

  it("renders a labelled section and an accessible expand control", () => {
    const html = render(5);

    expect(html).toContain('aria-labelledby="search-day-2026-11-16-title"');
    expect(html).toContain('id="search-day-2026-11-16-title"');
    expect(html).toContain('id="search-day-2026-11-16-list"');
    expect(html).toContain('aria-controls="search-day-2026-11-16-list"');
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain("rounded-[28px] bg-app-card");
    expect(html).toContain("px-[15px] py-[5px]");
  });
});
