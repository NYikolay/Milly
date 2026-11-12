import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { DueStep, resolveDueTimeChange } from "./due-step";
import type { DueStepProps, DueStepValue } from "./due-step";

const now = new Date("2026-11-05T13:07:42Z");

function render(
  overrides: Partial<DueStepValue> = {},
  props: Partial<DueStepProps> = {},
) {
  return renderToStaticMarkup(
    createElement(DueStep, {
      value: {
        date: "2026-11-05",
        time: "16:00",
        isRecurring: false,
        ...overrides,
      },
      timeZone: "Europe/Moscow",
      now,
      onChange: () => {},
      onApply: () => {},
      ...props,
    }),
  );
}

describe("resolveDueTimeChange", () => {
  const nowAt20 = new Date("2026-11-05T17:00:00Z");

  it("reverts a past time for today to the previous value", () => {
    expect(
      resolveDueTimeChange("2026-11-05", "19:30", "Europe/Moscow", nowAt20, "20:30"),
    ).toBe("20:30");
    expect(
      resolveDueTimeChange("2026-11-05", "18:00", "Europe/Moscow", nowAt20, "19:00"),
    ).toBe("19:00");
  });

  it("accepts the current or a future time for today", () => {
    expect(
      resolveDueTimeChange("2026-11-05", "20:00", "Europe/Moscow", nowAt20, "20:30"),
    ).toBe("20:00");
    expect(
      resolveDueTimeChange("2026-11-05", "21:00", "Europe/Moscow", nowAt20, "20:30"),
    ).toBe("21:00");
  });

  it("accepts any time for another date", () => {
    expect(
      resolveDueTimeChange("2026-11-06", "10:00", "Europe/Moscow", nowAt20, "20:30"),
    ).toBe("10:00");
  });
});

describe("DueStep", () => {
  it("renders the calendar, time input, toggle and one-off hint", () => {
    const html = render();

    expect(html).toContain("Ноябрь 2026");
    expect(html).toContain('type="time"');
    expect(html).toContain("Регулярная задача");
    expect(html).toContain("Сегодня, 16:00");
    expect(html).toContain("Готово");
  });

  it("keeps the divider above time and removes bottom borders", () => {
    const html = render();

    expect(html).toContain("border-t border-app-stroke");
    expect(html).not.toContain("border-b");
  });

  it("renders the recurring hint", () => {
    const html = render({
      date: "2026-11-11",
      isRecurring: true,
    });

    expect(html).toContain("С 11.11.2026, ежедневно в 16:00");
  });

  it("renders the one-off hint for another date", () => {
    const html = render({ date: "2026-11-11" });

    expect(html).toContain("На 11.11.2026, 16:00");
  });

  it("clamps a past date to today", () => {
    const html = render({ date: "2020-01-01" });

    expect(html).toContain("Сегодня, 16:00");
    expect(html).not.toContain("01.01.2020");
  });

  it("disables apply and shows the helper when the time is empty", () => {
    const html = render({ time: "" });

    expect(html).toContain("Укажите время");
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Готово<\/button>/);
  });

  it("sets the minimum time to now for today's date", () => {
    const html = render(
      { time: "20:30" },
      { now: new Date("2026-11-05T17:00:00Z") },
    );

    expect(html).toContain('min="20:00"');
  });

  it("does not set a minimum time for another date", () => {
    const html = render(
      { date: "2026-11-06", time: "10:00" },
      { now: new Date("2026-11-05T17:00:00Z") },
    );

    expect(html).not.toContain("min=");
  });

  it("keeps apply enabled when the time is valid", () => {
    const html = render();

    expect(html).not.toContain("Укажите время");
    expect(html).not.toMatch(
      /<button[^>]*disabled=""[^>]*>Готово<\/button>/,
    );
  });

  it("uses today as the minimum date", () => {
    const html = render();

    expect(html).toMatch(
      /<button[^>]*aria-label="Предыдущий месяц"[^>]*disabled=""/,
    );
  });

  it("shows the update error above the apply button", () => {
    const html = render(
      {},
      { error: "Не удалось изменить срок. Попробуйте ещё раз." },
    );

    expect(html).toContain('role="alert"');
    expect(html).toContain("Не удалось изменить срок. Попробуйте ещё раз.");
    expect(html.indexOf('role="alert"')).toBeLessThan(
      html.indexOf("Готово"),
    );
  });

  it("disables apply and marks it busy while pending", () => {
    const html = render({}, { isPending: true });

    expect(html).toMatch(
      /<button(?=[^>]*aria-busy="true")(?=[^>]*disabled="")[^>]*>Готово<\/button>/,
    );
  });
});
