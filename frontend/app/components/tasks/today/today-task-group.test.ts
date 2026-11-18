import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TaskResponse } from "~/lib/tasks/types";

import { TodayTaskGroup } from "./today-task-group";

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 1,
    series_id: null,
    project_id: null,
    title: "Задача",
    description: null,
    priority: "neither",
    due_date: "2026-11-06",
    due_time: "11:00:00",
    all_day: false,
    timezone: "Europe/Moscow",
    due_at: "2026-11-06T08:00:00.000Z",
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
    created_at: "2026-11-06T07:00:00.000Z",
    updated_at: "2026-11-06T07:00:00.000Z",
    ...overrides,
  };
}

function tasks(count: number): TaskResponse[] {
  return Array.from({ length: count }, (_, index) =>
    task({ id: index + 1, title: `Задача ${index + 1}` }),
  );
}

function render(
  props: Partial<Parameters<typeof TodayTaskGroup>[0]> = {},
): string {
  return renderToStaticMarkup(
    createElement(TodayTaskGroup, {
      id: "planned",
      title: "В планах",
      tasks: tasks(4),
      previewLimit: 3,
      expanded: false,
      onToggleExpanded: () => {},
      projectsById: new Map(),
      timeZone: "Europe/Moscow",
      now: new Date("2026-11-06T07:00:00.000Z"),
      pendingTaskKey: null,
      onToggleTask: () => {},
      onOpenTask: () => {},
      ...props,
    }),
  );
}

function countCheckboxes(html: string): number {
  return html.match(/role="checkbox"/g)?.length ?? 0;
}

describe("TodayTaskGroup", () => {
  it("renders the heading and a collapsed preview", () => {
    const html = render();

    expect(html).toContain("<h2");
    expect(html).toContain("text-[16px] font-semibold leading-[19px]");
    expect(html).toContain("В планах");
    expect(html).toContain("Посмотреть все (4)");
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain('aria-controls="planned-list"');
    expect(html).toContain('id="planned-list"');
    expect(countCheckboxes(html)).toBe(3);
  });

  it("renders every task when expanded", () => {
    const html = render({ expanded: true });

    expect(html).toContain("Свернуть");
    expect(html).toContain('aria-expanded="true"');
    expect(countCheckboxes(html)).toBe(4);
  });

  it("places the show-all control above the list in the heading row", () => {
    const html = render();

    expect(html.indexOf("Посмотреть все (4)")).toBeLessThan(
      html.indexOf('id="planned-list"'),
    );
    expect(html).not.toContain("Свернуть");
  });

  it("puts the collapse control at the bottom of the card after the last task", () => {
    const html = render({ expanded: true });
    const listStart = html.indexOf('id="planned-list"');
    const lastTask = html.indexOf("Задача 4");
    const collapse = html.indexOf("Свернуть");

    expect(listStart).toBeLessThan(lastTask);
    expect(lastTask).toBeLessThan(collapse);
    expect(html).not.toContain("Посмотреть все");
    expect(html).toContain("flex justify-center pb-[15px]");
    expect(html).toContain("overflow-hidden");
  });

  it("hides the expand control when everything fits the preview", () => {
    const html = render({ tasks: tasks(2), previewLimit: 2 });

    expect(html).not.toContain("Посмотреть все");
    expect(countCheckboxes(html)).toBe(2);
  });

  it("pushes the expand control to the opposite edge from the title", () => {
    const html = render();

    expect(html).toContain("justify-between");
  });

  it("forwards a className to the section", () => {
    const html = render({ className: "pt-[15px]" });

    expect(html).toContain("pt-[15px]");
  });

  it("renders the list as a rounded card with inner padding", () => {
    const html = render();

    expect(html).toContain("rounded-[28px] bg-app-card");
    expect(html).toContain("px-[15px] py-[5px]");
  });

  it("matches the pending key for a virtual occurrence", () => {
    const html = render({
      tasks: [
        task({
          id: null,
          series_id: 7,
          occurrence_on: "2026-11-06",
          title: "Виртуальная",
        }),
        task({ id: 2, title: "Обычная" }),
      ],
      pendingTaskKey: "occurrence:7:2026-11-06",
    });

    expect(html.match(/aria-busy="true"/g)?.length).toBe(1);
    expect(countCheckboxes(html)).toBe(2);
  });

  it("keeps distinct keys for virtual occurrences with a null id", () => {
    const html = render({
      tasks: [
        task({ id: null, series_id: 7, occurrence_on: "2026-11-06" }),
        task({ id: null, series_id: 7, occurrence_on: "2026-11-07" }),
      ],
      pendingTaskKey: "occurrence:7:2026-11-07",
    });

    expect(countCheckboxes(html)).toBe(2);
    expect(html.match(/aria-busy="true"/g)?.length).toBe(1);
  });
});
