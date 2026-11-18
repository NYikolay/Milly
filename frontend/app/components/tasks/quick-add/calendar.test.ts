import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Calendar } from "./calendar";

describe("Calendar", () => {
  it("renders a Monday-first November 2026 grid with the selected day", () => {
    const html = renderToStaticMarkup(
      createElement(Calendar, {
        value: "2026-11-11",
        today: "2026-11-05",
        onSelect: () => {},
      }),
    );

    expect(html).toContain("Ноябрь 2026");
    expect(html).toContain("ПН");
    expect(html).toContain('aria-selected="true"');
    expect(html.match(/role="gridcell"/g)).toHaveLength(42);
  });

  it("renders a single month grid inside an overflow-hidden wrapper", () => {
    const html = renderToStaticMarkup(
      createElement(Calendar, {
        value: "2026-11-11",
        today: "2026-11-05",
        onSelect: () => {},
      }),
    );

    expect(html.match(/role="gridcell"/g)).toHaveLength(42);
    expect(html.match(/role="grid"/g)).toHaveLength(1);
    expect(html).toContain("overflow-hidden");
    expect(html).toContain("touch-pan-y");
  });

  it("uses the faint token for days outside the month", () => {
    const html = renderToStaticMarkup(
      createElement(Calendar, {
        value: "2026-11-11",
        today: "2026-11-05",
        onSelect: () => {},
      }),
    );

    expect(html).toContain("text-app-faint");
    expect(html).not.toContain("text-app-stroke");
  });

  it("paints explicit backgrounds on the month and every day cell", () => {
    const html = renderToStaticMarkup(
      createElement(Calendar, {
        value: "2026-11-11",
        today: "2026-11-05",
        onSelect: () => {},
      }),
    );

    expect(html).toContain("bg-app-card");
    expect(html).toContain("bg-app-accent");
    expect(html.match(/bg-app-card/g)?.length).toBeGreaterThanOrEqual(42);
    expect(html).not.toContain("transition-colors");
  });

  it("disables past days and previous-month navigation", () => {
    const html = renderToStaticMarkup(
      createElement(Calendar, {
        value: "2026-11-11",
        today: "2026-11-05",
        minDate: "2026-11-05",
        onSelect: () => {},
      }),
    );

    const cells = html.match(/<button[^>]*role="gridcell"[^>]*>/g) ?? [];
    const disabledCells = cells.filter((cell) => cell.includes('disabled=""'));

    expect(disabledCells).toHaveLength(10);
    expect(html).toMatch(
      /<button[^>]*aria-label="Предыдущий месяц"[^>]*disabled=""/,
    );
  });
});
