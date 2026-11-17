import { createElement } from "react";
import type { ButtonHTMLAttributes } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { CalendarProps } from "~/components/tasks/quick-add/calendar";
import type { SwitchProps } from "~/components/ui/switch";
import type { TimeInputProps } from "~/components/ui/time-input";
import { createPresetRepeat } from "~/lib/tasks/repeat";
import type { ScheduleDraft } from "~/lib/tasks/schedule";

import { ScheduleStep } from "./schedule-step";
import type { ScheduleStepProps } from "./schedule-step";

const controls = vi.hoisted(() => ({
  switches: {} as Record<string, (checked: boolean) => void>,
  times: {} as Record<string, (value: string) => void>,
  calendar: undefined as CalendarProps | undefined,
  primaryAction: undefined as (() => void) | undefined,
}));

vi.mock("~/components/ui/bottom-sheet", async (importActual) => {
  const actual = await importActual<
    typeof import("~/components/ui/bottom-sheet")
  >();

  return {
    ...actual,
    BottomSheetPrimaryAction: (
      props: ButtonHTMLAttributes<HTMLButtonElement>,
    ) => {
      controls.primaryAction = props.onClick as (() => void) | undefined;
      return createElement(actual.BottomSheetPrimaryAction, props);
    },
  };
});

vi.mock("~/components/ui/switch", async (importActual) => {
  const actual = await importActual<typeof import("~/components/ui/switch")>();

  return {
    ...actual,
    Switch: (props: SwitchProps) => {
      controls.switches[props.label] = props.onCheckedChange;
      return createElement(actual.Switch, props);
    },
  };
});

vi.mock("~/components/ui/time-input", async (importActual) => {
  const actual = await importActual<
    typeof import("~/components/ui/time-input")
  >();

  return {
    ...actual,
    TimeInput: (props: TimeInputProps) => {
      controls.times[props.ariaLabel ?? "Время"] = props.onChange;
      return createElement(actual.TimeInput, props);
    },
  };
});

vi.mock("~/components/tasks/quick-add/calendar", async (importActual) => {
  const actual = await importActual<
    typeof import("~/components/tasks/quick-add/calendar")
  >();

  return {
    ...actual,
    Calendar: (props: CalendarProps) => {
      controls.calendar = props;
      return createElement(actual.Calendar, props);
    },
  };
});

const now = new Date("2026-11-05T13:07:42Z");

const defaults: ScheduleDraft = {
  dueDate: "2026-11-05",
  dueTime: "16:00",
  allDay: false,
  repeat: null,
  deadlineEnabled: false,
  deadlineDate: "2026-11-05",
  deadlineTime: "16:00",
};

function render(
  overrides: Partial<ScheduleDraft> = {},
  props: Partial<ScheduleStepProps> = {},
): string {
  controls.switches = {};
  controls.times = {};
  controls.calendar = undefined;
  controls.primaryAction = undefined;

  return renderToStaticMarkup(
    createElement(ScheduleStep, {
      value: { ...defaults, ...overrides },
      timeZone: "Europe/Moscow",
      now,
      allowDeadline: true,
      onChange: () => {},
      onApply: () => {},
      ...props,
    }),
  );
}

function hasDateRow(html: string, expanded: boolean): boolean {
  return new RegExp(
    `<button(?=[^>]*aria-label="Дата задачи")(?=[^>]*aria-expanded="${expanded}")[^>]*>`,
  ).test(html);
}

function isApplyDisabled(html: string): boolean {
  return /<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/.test(html);
}

describe("ScheduleStep", () => {
  it("hides the time and expands the calendar for an all-day task", () => {
    const html = render({ allDay: true });

    expect(html).toContain("Весь день");
    expect(html).not.toContain('type="time"');
    expect(html).toContain("Ноябрь 2026");
    expect(hasDateRow(html, true)).toBe(true);
  });

  it("shows the time and keeps the calendar collapsed for a timed task", () => {
    const html = render();

    expect(html).toContain("16:00");
    expect(html).not.toContain('type="time"');
    expect(html).not.toContain("Ноябрь 2026");
    expect(hasDateRow(html, false)).toBe(true);
  });

  it("wraps the due calendar in a collapsible block", () => {
    const html = render({ allDay: true });

    expect(html).toContain("Ноябрь 2026");
    expect(html).toContain("overflow-hidden");
    expect(html).toContain("-mx-[10px] px-[10px]");
  });

  it("renders the date summary and the repeat summary", () => {
    const html = render({ dueDate: "2026-11-13" });

    expect(html).toContain("Пятница, 13 нояб. 2026 г.");
    expect(html).toContain("Не повторяется");
  });

  it("renders the repeat summary for a preset", () => {
    const html = render({ repeat: createPresetRepeat("week") });

    expect(html).toContain("Каждую неделю");
    expect(html).not.toContain("Не повторяется");
  });

  it("hides the deadline section when deadlines are not allowed", () => {
    const html = render({}, { allowDeadline: false });

    expect(html).not.toContain("Дедлайн");
  });

  it("renders the deadline switch when deadlines are allowed", () => {
    const html = render();

    expect(html).toContain("Дедлайн");
  });

  it("hides the deadline and explains it for a repeating task", () => {
    const html = render({ repeat: createPresetRepeat("day") });

    expect(html).not.toContain("Дедлайн");
    expect(html).toContain("У повторяющихся задач дедлайна нет");
  });

  it("renders a single stacked up-down chevron in the repeat row", () => {
    const html = render();

    expect(html).toContain("chevron-up-down.svg");
    expect(html).not.toContain("-ml-[9px]");
  });

  it("uses 16px row labels and white row icons", () => {
    const html = render();

    expect(html).toContain('size-5 text-app-text"');
    expect(html).toContain('text-[16px] text-app-text"');
    expect(html).toContain("text-[16px] text-app-text-secondary");
    expect(html).toContain("text-[16px] text-app-accent");
  });

  it("uses the frame spacing for the date, repeat and deadline rows", () => {
    const html = render();

    expect(html).toContain("mt-[10px]");
    expect(html).toContain("min-h-[36px] pb-[15px]");
    expect(html.match(/min-h-\[43px\]/g)).toHaveLength(2);
    expect(html.match(/flex h-7 items-center/g)).toHaveLength(2);
    expect(html).not.toContain("mt-[15px] border-t border-app-stroke pt-[15px]");
    expect(html).not.toContain("pt-[17px]");
  });

  it("renders the repeat chevron at 24px in the primary text color", () => {
    const html = render();

    expect(html).toContain('size-6 text-app-text"');
  });

  it("renders the locked repeat state without opening the menu", () => {
    const html = render({ repeat: createPresetRepeat("day") }, { repeatLocked: true });

    expect(html).toContain("Повторение отключено");
    expect(html).toMatch(
      /<button(?=[^>]*aria-label="Повторение отключено")[^>]*disabled=""/,
    );
    expect(html).not.toContain("Каждый день");
  });

  it("shows the update error above the apply button", () => {
    const html = render(
      {},
      { error: "Не удалось изменить срок. Попробуйте ещё раз." },
    );

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось изменить срок. Попробуйте ещё раз.");
    expect(html.indexOf('role="alert"')).toBeLessThan(html.indexOf("Готово"));
  });

  it("disables apply and shows the validation error for an empty time", () => {
    const html = render({ dueTime: "" });

    expect(html).toContain("Укажите время");
    expect(html).toContain('role="alert"');
    expect(isApplyDisabled(html)).toBe(true);
  });

  it("disables apply for a deadline earlier than the due time", () => {
    const html = render({
      deadlineEnabled: true,
      deadlineDate: "2026-11-04",
      deadlineTime: "10:00",
    });

    expect(html).toContain("Дедлайн не может быть раньше срока задачи.");
    expect(isApplyDisabled(html)).toBe(true);
  });

  it("keeps apply enabled for a valid deadline", () => {
    const html = render({
      deadlineEnabled: true,
      deadlineDate: "2026-11-06",
      deadlineTime: "10:00",
    });

    expect(isApplyDisabled(html)).toBe(false);
  });

  it("disables apply and marks it busy while pending", () => {
    const html = render({}, { isPending: true });

    expect(html).toMatch(
      /<button(?=[^>]*aria-busy="true")(?=[^>]*disabled="")[^>]*>Готово<\/button>/,
    );
  });

  it("uses today as the calendar minimum", () => {
    render({ allDay: true });

    expect(controls.calendar?.minDate).toBe("2026-11-05");
    expect(controls.calendar?.maxDate).toBe("2100-12-31");
  });

  it("toggles all-day and requests haptic feedback", () => {
    const onChange = vi.fn();
    const onToggleHaptic = vi.fn();

    render({}, { onChange, onToggleHaptic });
    controls.switches["Весь день"](true);

    expect(onChange).toHaveBeenCalledWith({ allDay: true });
    expect(onToggleHaptic).toHaveBeenCalledTimes(1);
  });

  it("repairs an invalid deadline time when switching to all-day", () => {
    const onChange = vi.fn();

    render(
      { deadlineEnabled: true, deadlineTime: "" },
      { onChange },
    );
    controls.switches["Весь день"](true);

    expect(onChange).toHaveBeenCalledWith({
      allDay: true,
      deadlineTime: "17:00",
    });
  });

  it("disables apply for an invalid all-day deadline time", () => {
    const html = render({
      allDay: true,
      deadlineEnabled: true,
      deadlineTime: "",
    });

    expect(html).toContain("Укажите время");
    expect(isApplyDisabled(html)).toBe(true);
  });

  it("enables the deadline with the current due date and time", () => {
    const onChange = vi.fn();

    render(
      { dueDate: "2026-11-10", dueTime: "17:00" },
      { onChange },
    );
    controls.switches["Дедлайн"](true);

    expect(onChange).toHaveBeenCalledWith({
      deadlineEnabled: true,
      deadlineDate: "2026-11-10",
      deadlineTime: "17:00",
    });
  });

  it("uses the next-hour default for an all-day deadline", () => {
    const onChange = vi.fn();

    render({ allDay: true, dueDate: "2026-11-10" }, { onChange });
    controls.switches["Дедлайн"](true);

    expect(onChange).toHaveBeenCalledWith({
      deadlineEnabled: true,
      deadlineDate: "2026-11-10",
      deadlineTime: "17:00",
    });
  });

  it("shows the deadline time editor for timed deadlines", () => {
    const html = render({ deadlineEnabled: true });

    expect(html).toContain('aria-label="Время дедлайна"');
    expect(controls.times["Время дедлайна"]).toBeTypeOf("function");
  });

  it("hides the deadline time editor for all-day deadlines", () => {
    const html = render({ allDay: true, deadlineEnabled: true });

    expect(html).not.toContain('aria-label="Время дедлайна"');
    expect(controls.times["Время дедлайна"]).toBeUndefined();
  });

  it("patches the deadline time", () => {
    const onChange = vi.fn();

    render({ deadlineEnabled: true }, { onChange });
    controls.times["Время дедлайна"]("18:00");

    expect(onChange).toHaveBeenCalledWith({ deadlineTime: "18:00" });
  });

  it("renders repeat settings without a duplicate header when controlled", () => {
    const html = render({}, { step: "repeat" });

    expect(html).toContain("Интервал");
    expect(html).toContain("Окончание");
    expect(html).not.toContain("Повтор задачи");
    expect(html).not.toContain('aria-label="Назад"');
  });

  it("returns to the date step through onStepChange after applying repeat settings", () => {
    const onChange = vi.fn();
    const onStepChange = vi.fn();

    render({}, { step: "repeat", onChange, onStepChange });
    controls.primaryAction?.();

    expect(onChange).toHaveBeenCalledWith({
      repeat: createPresetRepeat("day"),
    });
    expect(onStepChange).toHaveBeenCalledWith("date");
  });

  it("selects a date from the calendar", () => {
    const onChange = vi.fn();

    render({ allDay: true }, { onChange });
    controls.calendar?.onSelect("2026-11-06");

    expect(onChange).toHaveBeenCalledWith({ dueDate: "2026-11-06" });
  });

  it("clamps the repeat until date after the due date moves", () => {
    const onChange = vi.fn();

    render(
      {
        allDay: true,
        repeat: {
          period: "day",
          interval: 1,
          end: { type: "until", date: "2026-11-06" },
        },
      },
      { onChange },
    );
    controls.calendar?.onSelect("2026-11-10");

    expect(onChange).toHaveBeenCalledWith({
      dueDate: "2026-11-10",
      repeat: {
        period: "day",
        interval: 1,
        end: { type: "until", date: "2026-11-10" },
      },
    });
  });
});
