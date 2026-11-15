import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ScheduleStepProps } from "~/components/tasks/schedule/schedule-step";
import { createPresetRepeat } from "~/lib/tasks/repeat";
import type { TaskResponse } from "~/lib/tasks/types";

import {
  resolveTaskDueScope,
  shouldShowTaskDueScopeSelector,
  shouldStopRepeating,
  TaskDueSheet,
  type TaskDueSheetProps,
} from "./task-due-sheet";

const sheet = vi.hoisted(() => ({
  open: false,
  title: "",
  onBack: undefined as (() => void) | undefined,
  showCloseButton: false,
  swipeToClose: false,
  panelAnimateLayout: false,
  expanded: false,
  bodyClassName: "",
}));

const schedule = vi.hoisted(() => ({
  props: null as ScheduleStepProps | null,
}));

vi.mock("~/components/ui/bottom-sheet", async (importActual) => {
  const actual = await importActual<
    typeof import("~/components/ui/bottom-sheet")
  >();

  return {
    ...actual,
    BottomSheet: (props: {
      open: boolean;
      title: string;
      onBack?: () => void;
      showCloseButton?: boolean;
      swipeToClose?: boolean;
      panelAnimateLayout?: boolean;
      expanded?: boolean;
      bodyClassName?: string;
      children: ReactNode;
    }) => {
      sheet.open = props.open;
      sheet.title = props.title;
      sheet.onBack = props.onBack;
      sheet.showCloseButton = props.showCloseButton === true;
      sheet.swipeToClose = props.swipeToClose === true;
      sheet.panelAnimateLayout = props.panelAnimateLayout === true;
      sheet.expanded = props.expanded === true;
      sheet.bodyClassName = props.bodyClassName ?? "";

      return createElement("div", null, props.children);
    },
  };
});

vi.mock("~/components/tasks/schedule/schedule-step", async (importActual) => {
  const actual = await importActual<
    typeof import("~/components/tasks/schedule/schedule-step")
  >();

  return {
    ...actual,
    ScheduleStep: (props: ScheduleStepProps) => {
      schedule.props = props;

      return createElement(actual.ScheduleStep, props);
    },
  };
});

const NOW = new Date("2026-11-08T10:00:00.000Z");

function task(overrides: Partial<TaskResponse> = {}): TaskResponse {
  return {
    id: 42,
    series_id: null,
    project_id: null,
    title: "Задача",
    description: null,
    priority: "neither",
    due_date: "2026-11-08",
    due_time: "16:00:00",
    all_day: false,
    timezone: "Europe/Moscow",
    due_at: "2026-11-08T13:00:00.000Z",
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

function render(props: Partial<TaskDueSheetProps> = {}): string {
  return renderToStaticMarkup(
    createElement(TaskDueSheet, {
      open: true,
      task: task(),
      timeZone: "Europe/Moscow",
      now: NOW,
      isPending: false,
      error: null,
      onOpenChange: () => {},
      onSave: () => {},
      ...props,
    }),
  );
}

function scheduleProps(): ScheduleStepProps {
  if (schedule.props === null) {
    throw new Error("ScheduleStep props were not captured");
  }

  return schedule.props;
}

beforeEach(() => {
  schedule.props = null;
});

describe("TaskDueSheet", () => {
  it("configures the bottom sheet for this step", () => {
    render();

    expect(sheet.open).toBe(true);
    expect(sheet.title).toBe("Дата и время задачи");
    expect(sheet.onBack).toBeUndefined();
    expect(sheet.showCloseButton).toBe(true);
    expect(sheet.swipeToClose).toBe(true);
    expect(sheet.panelAnimateLayout).toBe(true);
    expect(sheet.expanded).toBe(true);
    expect(sheet.bodyClassName).toBe("px-[15px] pt-[15px]");
  });

  it("passes the closed state through", () => {
    render({ open: false });

    expect(sheet.open).toBe(false);
  });

  it("renders the shared schedule step without the old recurring switch", () => {
    const html = render();
    const props = scheduleProps();

    expect(html).toContain("Весь день");
    expect(html).toContain("Не повторяется");
    expect(html).toContain("Дедлайн");
    expect(html).toContain("Готово");
    expect(html).not.toContain("Регулярная задача");
    expect(props.allowDeadline).toBe(true);
    expect(props.step).toBe("date");
    expect(props.onStepChange).toBeTypeOf("function");
  });

  it("initializes the draft from a timed task", () => {
    render();

    expect(scheduleProps().value).toEqual({
      dueDate: "2026-11-08",
      dueTime: "16:00",
      allDay: false,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-08",
      deadlineTime: "16:00",
    });
  });

  it("initializes the draft from an all-day task", () => {
    render({
      task: task({
        due_date: "2026-11-09",
        due_time: null,
        all_day: true,
      }),
    });

    expect(scheduleProps().value).toEqual({
      dueDate: "2026-11-09",
      dueTime: "14:00",
      allDay: true,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-09",
      deadlineTime: "14:00",
    });
  });

  it("initializes the draft from repeat and deadline values", () => {
    const weekly = createPresetRepeat("week");

    render({
      task: task({
        repeat: weekly,
        deadline_at: "2026-11-09T13:00:00.000Z",
      }),
    });

    expect(scheduleProps().value).toEqual({
      dueDate: "2026-11-08",
      dueTime: "16:00",
      allDay: false,
      repeat: weekly,
      deadlineEnabled: true,
      deadlineDate: "2026-11-09",
      deadlineTime: "16:00",
    });
  });

  it("closes without a request when the schedule did not change", () => {
    const onOpenChange = vi.fn();
    const onSave = vi.fn();

    render({ onOpenChange, onSave });
    scheduleProps().onApply(scheduleProps().value);

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onSave).not.toHaveBeenCalled();
  });

  it("saves the schedule update when the draft changed", () => {
    const onOpenChange = vi.fn();
    const onSave = vi.fn();

    render({ onOpenChange, onSave });
    scheduleProps().onApply({
      ...scheduleProps().value,
      dueDate: "2026-11-09",
    });

    expect(onSave).toHaveBeenCalledWith({
      due_date: "2026-11-09",
      due_time: "16:00:00",
      all_day: false,
    });
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
  });

  it("shows the scope selector for a series date change", () => {
    const seriesTask = task({ series_id: 7, repeat: createPresetRepeat("week") });
    const html = render({ task: seriesTask });

    expect(html).toContain("Эта задача");
    expect(html).toContain("Все задачи");
    expect(
      shouldShowTaskDueScopeSelector(
        seriesTask,
        { due_date: "2026-11-09", due_time: "16:00:00", all_day: false },
        false,
      ),
    ).toBe(true);
    expect(
      resolveTaskDueScope(
        seriesTask,
        { due_date: "2026-11-09", due_time: "16:00:00", all_day: false },
        "this",
        false,
      ),
    ).toBe("this");
  });

  it("hides the selector and sends all scope when repeat changes", () => {
    const seriesTask = task({ series_id: 7, repeat: createPresetRepeat("week") });
    const repeatUpdate = { repeat: createPresetRepeat("day") };

    expect(
      shouldShowTaskDueScopeSelector(seriesTask, repeatUpdate, false),
    ).toBe(false);
    expect(
      resolveTaskDueScope(seriesTask, repeatUpdate, "this", false),
    ).toBe("all");
  });

  it("forces all scope when requiresAllScope is set", () => {
    const seriesTask = task({ series_id: 7, repeat: createPresetRepeat("week") });
    const dateUpdate = { due_date: "2026-11-09" };

    expect(
      shouldShowTaskDueScopeSelector(seriesTask, dateUpdate, true),
    ).toBe(false);
    expect(resolveTaskDueScope(seriesTask, dateUpdate, "this", true)).toBe(
      "all",
    );
  });

  it("sends no scope for a one-off task", () => {
    expect(resolveTaskDueScope(task(), { due_date: "2026-11-09" }, "this")).toBe(
      undefined,
    );
    expect(
      shouldShowTaskDueScopeSelector(task(), { due_date: "2026-11-09" }, false),
    ).toBe(false);
  });

  it("confirms stopping only when a series repeat is cleared", () => {
    const seriesTask = task({ series_id: 7, repeat: createPresetRepeat("week") });

    expect(shouldStopRepeating(seriesTask, null)).toBe(true);
    expect(shouldStopRepeating(seriesTask, createPresetRepeat("day"))).toBe(
      false,
    );
    expect(
      shouldStopRepeating(
        task({ series_id: 7, repeat: null }),
        null,
      ),
    ).toBe(false);
    expect(shouldStopRepeating(task(), null)).toBe(false);
  });

  it("applies a series date change with the selected scope", () => {
    const onSave = vi.fn();

    render({
      task: task({ series_id: 7, repeat: createPresetRepeat("week") }),
      onSave,
      scope: "this",
    });
    scheduleProps().onApply({
      ...scheduleProps().value,
      dueDate: "2026-11-09",
    });

    expect(onSave).toHaveBeenCalledWith(
      {
        due_date: "2026-11-09",
        due_time: "16:00:00",
        all_day: false,
      },
      "this",
    );
  });

  it("applies a series repeat change with all scope", () => {
    const onSave = vi.fn();

    render({
      task: task({ series_id: 7, repeat: createPresetRepeat("week") }),
      onSave,
      scope: "this",
    });
    scheduleProps().onApply({
      ...scheduleProps().value,
      repeat: createPresetRepeat("day"),
    });

    expect(onSave).toHaveBeenCalledWith(
      {
        repeat: createPresetRepeat("day"),
      },
      "all",
    );
  });

  it("clears the deadline without a scope when a one-off starts repeating", () => {
    const onSave = vi.fn();

    render({
      task: task({ deadline_at: "2026-11-09T13:00:00.000Z" }),
      onSave,
    });
    scheduleProps().onApply({
      ...scheduleProps().value,
      repeat: createPresetRepeat("day"),
    });

    expect(onSave).toHaveBeenCalledWith({
      deadline_at: null,
      repeat: createPresetRepeat("day"),
    });
  });

  it("disables the repeat row for a recurrence-locked task", () => {
    const html = render({ task: task({ recurrence_locked: true }) });

    expect(html).toContain("Повторение отключено");
    expect(scheduleProps().repeatLocked).toBe(true);
  });

  it("tolerates an invalid timed deadline time when applying", () => {
    const onSave = vi.fn();

    render({ onSave });

    expect(() =>
      scheduleProps().onApply({
        ...scheduleProps().value,
        deadlineEnabled: true,
        deadlineTime: "",
      }),
    ).not.toThrow();
    expect(onSave).not.toHaveBeenCalled();
  });

  it("tolerates an invalid all-day deadline time when applying", () => {
    const onSave = vi.fn();

    render({
      task: task({ due_time: null, all_day: true }),
      onSave,
    });

    expect(() =>
      scheduleProps().onApply({
        ...scheduleProps().value,
        deadlineEnabled: true,
        deadlineTime: "",
      }),
    ).not.toThrow();
    expect(onSave).not.toHaveBeenCalled();
  });

  it("shows the update error and pending state", () => {
    const html = render({
      isPending: true,
      error: "Не удалось изменить срок. Попробуйте ещё раз.",
    });
    const props = scheduleProps();

    expect(props.isPending).toBe(true);
    expect(props.error).toBe("Не удалось изменить срок. Попробуйте ещё раз.");
    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось изменить срок. Попробуйте ещё раз.");
    expect(html).toMatch(/<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/);
  });
});
