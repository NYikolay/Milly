import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { TaskResponse } from "~/lib/tasks/types";

import {
  TaskEditScreen,
  type TaskEditScreenProps,
} from "./task-edit-screen";

const routeState = vi.hoisted(() => ({
  contentArgs: undefined as unknown[] | undefined,
  mutation: {
    isPending: false,
    isError: false,
    error: null as Error | null,
    mutate: () => undefined,
    reset: () => undefined,
  },
}));

vi.mock("~/hooks/use-update-task-content", () => ({
  useUpdateTaskContent: (...args: unknown[]) => {
    routeState.contentArgs = args;

    return routeState.mutation;
  },
}));

const NOW = new Date("2026-11-08T10:00:00.000Z");
const TIME_ZONE = "Europe/Moscow";

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 1,
    series_id: null,
    project_id: null,
    title: "Записаться к доктору",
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
    created_at: "2026-11-05T07:00:00.000Z",
    updated_at: "2026-11-06T07:00:00.000Z",
    ...overrides,
  };
}

function render(props: Partial<TaskEditScreenProps> = {}): string {
  return renderToStaticMarkup(
    createElement(TaskEditScreen, {
      task: task(),
      labels: [],
      timeZone: TIME_ZONE,
      now: NOW,
      isCompletionPending: false,
      completionError: null,
      isPastDueWarning: false,
      onToggleCompleted: () => undefined,
      onDelete: () => undefined,
      onSaved: () => undefined,
      ...props,
    }),
  );
}

beforeEach(() => {
  routeState.contentArgs = undefined;
});

describe("TaskEditScreen", () => {
  it("renders prefilled fields, detail content and the save action", () => {
    const html = render();

    expect(html).toContain('aria-label="Редактирование задачи"');
    expect(html).toContain('value="Записаться к доктору"');
    expect(html).toContain("Сохранить");
    expect(html).toContain("Отметить выполненной");
    expect(html).toContain("Удалить задачу");
    expect(html).not.toContain("Изменить название и описание задачи");
  });

  it("shows the scope selector and defaults to this for a series", () => {
    const html = render({ task: task({ series_id: 7 }) });

    expect(html).toContain("Эта задача");
    expect(html).toContain("Все задачи");
    expect(routeState.contentArgs?.[2]).toBe("this");
  });

  it("hides the scope selector and sends no scope for a one-off task", () => {
    const html = render();

    expect(html).not.toContain("Эта задача");
    expect(routeState.contentArgs?.[2]).toBeUndefined();
  });

  it("disables the save action for an empty title", () => {
    const html = render({ task: task({ title: "   " }) });

    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Сохранить<\/button>/);
  });
});
