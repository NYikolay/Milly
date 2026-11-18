import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { QuickCalendar } from "./quick-calendar";

function render(selectedDate: string | null = null): string {
  return renderToStaticMarkup(
    createElement(QuickCalendar, {
      today: "2026-11-18",
      selectedDate,
      onSelectDate: vi.fn(),
      onOpenCalendar: vi.fn(),
    }),
  );
}

describe("QuickCalendar", () => {
  it("renders the Figma card shell, dates and month row", () => {
    const html = render();

    expect(html).toContain("rounded-[28px] bg-app-card");
    expect(html).toContain("Ноябрь, 2026");
    expect(html).toContain("Ср");
    expect(html).not.toContain("Ср.");
    expect(html).toContain("Календарь");
    expect(html).toContain('aria-haspopup="dialog"');
    expect(html).toContain("calendar-task.svg");
    expect(html).toContain("calendar.svg");
    expect(html).toContain("touch-pan-x");
    expect(html).toContain("[scrollbar-width:none]");
    expect(html).toContain("bg-gradient-to-l");
    expect(html.match(/aria-pressed="false"/g)?.length).toBe(91);
    expect(html).not.toContain('aria-pressed="true"');
  });

  it("marks exactly one selected date", () => {
    const html = render("2026-11-20");

    expect(html.match(/aria-pressed="true"/g)?.length).toBe(1);
    expect(html).toContain("bg-app-calendar-active-bg");
    expect(html).toContain("text-app-calendar-active-text");
    expect(html).not.toContain("bg-app-accent/15");
    expect(html).toContain('data-date="2026-11-20"');
  });

  it("uses theme-aware calendar surfaces without a cell shadow", () => {
    const html = render();

    expect(html).toContain("shadow-[var(--app-calendar-shadow)]");
    expect(html).not.toContain("shadow-[var(--app-calendar-cell-shadow)]");
    expect(html).toContain("bg-app-calendar-cell-bg");
    expect(html).toContain("border-app-calendar-cell-border");
    expect(html).toContain("text-app-calendar-weekday");
  });

  it("marks today with a single dot slot", () => {
    const html = render();

    expect(html.match(/data-today="true"/g)?.length).toBe(1);
    expect(html).not.toContain("Ср.");
  });

  it("includes a selected date outside the 90-day window", () => {
    const html = render("2026-11-17");

    expect(html.match(/aria-pressed="true"/g)?.length).toBe(1);
    expect(html.indexOf('data-date="2026-11-17"')).toBeLessThan(
      html.indexOf('data-date="2026-11-18"'),
    );
    expect(html.match(/aria-pressed="false"/g)?.length).toBe(91);
  });
});
