import { createElement } from "react";
import type { ButtonHTMLAttributes } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { createPresetRepeat } from "~/lib/tasks/repeat";
import type { TaskRepeat } from "~/lib/tasks/types";

import { RepeatSettingsStep } from "./repeat-settings-step";
import type { RepeatSettingsStepProps } from "./repeat-settings-step";

const actions = vi.hoisted(() => ({
  apply: undefined as (() => void) | undefined,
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
      actions.apply = props.onClick as (() => void) | undefined;
      return createElement(actual.BottomSheetPrimaryAction, props);
    },
  };
});

function buildRepeat(overrides: Partial<TaskRepeat> = {}): TaskRepeat {
  return { ...createPresetRepeat("day"), ...overrides };
}

function render(
  repeat: TaskRepeat,
  props: Partial<RepeatSettingsStepProps> = {},
): string {
  actions.apply = undefined;

  return renderToStaticMarkup(
    createElement(RepeatSettingsStep, {
      repeat,
      dueDate: "2026-11-05",
      onChange: () => {},
      onApply: () => {},
      ...props,
    }),
  );
}

function isApplyDisabled(html: string): boolean {
  return /<button(?=[^>]*disabled="")[^>]*>Готово<\/button>/.test(html);
}

function radioChecked(html: string, label: string): boolean {
  return new RegExp(
    `<button(?=[^>]*role="radio")(?=[^>]*aria-label="${label}")(?=[^>]*aria-checked="true")[^>]*>`,
  ).test(html);
}

describe("RepeatSettingsStep", () => {
  it("renders the interval and period controls", () => {
    const html = render(buildRepeat({ interval: 14 }));

    expect(html).not.toContain("Повтор задачи");
    expect(html).not.toContain('aria-label="Назад"');
    expect(html).toContain('value="14"');
    expect(html).toContain("День");
    expect(html).toContain("Повторять задачу с интервалом");
    expect(html).toContain(
      "Задача будет создана в вашем календаре согласно заданному интервалу",
    );
    expect(html).toMatch(
      /<button(?=[^>]*aria-label="Период повторения")(?=[^>]*h-\[51px\])(?=[^>]*text-\[16px\])[^>]*>/,
    );
  });

  it("selects the never end option", () => {
    const html = render(buildRepeat());

    expect(radioChecked(html, "Никогда")).toBe(true);
    expect(html).not.toContain("Ноябрь 2026");
    expect(html).toContain(
      "Задачи будут создаваться каждый день от выбранной даты бесконечно. Вы сможете изменить это свойство в дальнейшем.",
    );
  });

  it("renders the after-count option as a numeric input", () => {
    const html = render(
      buildRepeat({
        interval: 14,
        end: { type: "after_count", count: 10 },
      }),
    );

    expect(radioChecked(html, "После")).toBe(true);
    expect(html).not.toContain("Ноябрь 2026");
    expect(html).toMatch(
      /<input(?=[^>]*aria-label="Количество повторов")(?=[^>]*inputMode="numeric")[^>]*value="10"/,
    );
    expect(html).not.toContain("10 Повторов");
    expect(html).not.toMatch(/<button[^>]*aria-label="Количество повторов"/);
    expect(html).toContain(
      "Будет создано ровно 10 задач с шагом в 14 дней, после чего повторение остановится",
    );
  });

  it("keeps apply enabled for count 99", () => {
    const html = render(
      buildRepeat({ end: { type: "after_count", count: 99 } }),
    );

    expect(isApplyDisabled(html)).toBe(false);
  });

  it("disables apply for count 100", () => {
    const html = render(
      buildRepeat({ end: { type: "after_count", count: 100 } }),
    );

    expect(html).toContain("Укажите количество от 1 до 99");
    expect(isApplyDisabled(html)).toBe(true);
  });

  it("uses the Figma sizes for the interval and count inputs", () => {
    const html = render(
      buildRepeat({ end: { type: "after_count", count: 10 } }),
    );

    expect(html).toMatch(
      /<input(?=[^>]*aria-label="Интервал")(?=[^>]*w-\[114px\])(?=[^>]*text-\[16px\])(?=[^>]*font-semibold)(?=[^>]*text-app-accent)[^>]*>/,
    );
    expect(html).toMatch(
      /<input(?=[^>]*aria-label="Количество повторов")(?=[^>]*w-\[65px\])(?=[^>]*text-\[16px\])(?=[^>]*text-app-text)[^>]*>/,
    );
    expect(html).toContain("повторов");
  });

  it("uses a 10px selected radio dot and solid secondary borders", () => {
    const html = render(buildRepeat());

    expect(html).toContain("size-2.5");
    expect(html).toContain("border-app-text-secondary");
    expect(html).not.toContain("border-app-text-secondary/55");
  });

  it("renders the selected until date in secondary text", () => {
    const html = render(
      buildRepeat({ end: { type: "until", date: "2026-11-13" } }),
    );

    expect(html).toContain("text-[16px] text-app-text-secondary");
  });

  it("lets the until date button shrink so the row fits at 320px", () => {
    const html = render(
      buildRepeat({ end: { type: "until", date: "2026-11-13" } }),
    );

    expect(html).toMatch(
      /<button(?=[^>]*aria-label="Дата окончания")(?=[^>]*min-w-0)[^>]*>/,
    );
  });

  it("renders the until option with a calendar", () => {
    const html = render(
      buildRepeat({ end: { type: "until", date: "2026-11-13" } }),
    );

    expect(radioChecked(html, "Дата")).toBe(true);
    expect(html).toContain("Пятница, 13 нояб. 2026 г.");
    expect(html).toContain("Ноябрь 2026");
    expect(html).toMatch(
      /<button[^>]*aria-label="Предыдущий месяц"[^>]*disabled=""/,
    );
    expect(html).toContain(
      "Задачи будут создаваться каждый день до 13.11.2026 включительно",
    );
  });

  it("wraps the until calendar in a collapsible block", () => {
    const html = render(
      buildRepeat({ end: { type: "until", date: "2026-11-13" } }),
    );

    expect(html).toContain("Ноябрь 2026");
    expect(html).toContain("overflow-hidden");
    expect(html).toContain("-mx-[10px] px-[10px]");
  });

  it("clamps the until date to the due date", () => {
    const html = render(
      buildRepeat({ end: { type: "until", date: "2026-11-13" } }),
      { dueDate: "2026-11-20" },
    );

    expect(html).toContain("Пятница, 20 нояб. 2026 г.");
    expect(html).toContain(
      "Задачи будут создаваться каждый день до 20.11.2026 включительно",
    );
  });

  it("disables apply and explains an invalid interval", () => {
    const html = render(buildRepeat({ interval: 0 }));

    expect(html).toContain("Укажите интервал от 1 до 99");
    expect(isApplyDisabled(html)).toBe(true);
  });

  it("disables apply and explains an invalid count", () => {
    const html = render(
      buildRepeat({ end: { type: "after_count", count: 0 } }),
    );

    expect(html).toContain("Укажите количество от 1 до 99");
    expect(isApplyDisabled(html)).toBe(true);
  });

  it("renders an empty count input for a zero count", () => {
    const html = render(
      buildRepeat({ end: { type: "after_count", count: 0 } }),
    );

    expect(html).toMatch(
      /<input(?=[^>]*aria-label="Количество повторов")(?=[^>]*inputMode="numeric")[^>]*value=""/,
    );
    expect(html).toContain("Укажите количество от 1 до 99");
    expect(isApplyDisabled(html)).toBe(true);
  });

  it("disables apply and explains an until date before the due date", () => {
    const html = render(
      buildRepeat({ end: { type: "until", date: "2026-11-01" } }),
    );

    expect(html).toContain("Дата окончания не может быть раньше даты задачи");
    expect(isApplyDisabled(html)).toBe(true);
  });

  it("keeps apply enabled for valid settings", () => {
    const html = render(buildRepeat({ interval: 14 }));

    expect(isApplyDisabled(html)).toBe(false);
  });

  it("applies the current repeat", () => {
    const onApply = vi.fn();
    const repeat = buildRepeat({ interval: 14 });

    render(repeat, { onApply });

    actions.apply?.();

    expect(onApply).toHaveBeenCalledWith(repeat);
  });

  it("ignores apply while the repeat is invalid", () => {
    const onApply = vi.fn();

    render(buildRepeat({ interval: 0 }), { onApply });

    actions.apply?.();

    expect(onApply).not.toHaveBeenCalled();
  });
});
