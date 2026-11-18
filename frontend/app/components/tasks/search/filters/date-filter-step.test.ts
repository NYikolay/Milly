import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { DateFilterStep } from "./date-filter-step";

describe("DateFilterStep", () => {
  it("renders all-days selected by default below the calendar", () => {
    const onApply = vi.fn();
    const html = renderToStaticMarkup(
      createElement(DateFilterStep, {
        today: "2026-11-16",
        initialDate: null,
        onApply,
      }),
    );

    expect(html).toContain("Показать все дни");
    expect(html).toContain('role="radiogroup"');
    expect(html).toContain('aria-label="Дата"');
    expect(html).toContain('aria-checked="true"');
    expect(html).toContain("Показать задачи за все дни");
    expect(html).toContain("Ноябрь 2026");
    expect(html).toContain("border-t border-app-stroke");
    expect(html.indexOf("Ноябрь 2026")).toBeLessThan(
      html.indexOf("Показать все дни"),
    );
    expect(html.indexOf("Показать задачи за все дни")).toBeLessThan(
      html.indexOf("Показать все дни"),
    );
    expect(html).toContain("Готово");
  });

  it("renders a concrete date caption", () => {
    const html = renderToStaticMarkup(
      createElement(DateFilterStep, {
        today: "2026-11-16",
        initialDate: "2026-11-01",
        onApply: vi.fn(),
      }),
    );

    expect(html).toContain("Показать все задачи на 01.11.2026");
    expect(html).not.toContain('aria-checked="true"');
  });
});
