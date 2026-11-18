import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { FilterOptionRow } from "./filter-option-row";

describe("FilterOptionRow", () => {
  it("renders the Figma radio size and 16px label", () => {
    const html = renderToStaticMarkup(
      createElement(FilterOptionRow, {
        label: "Срочные и важные",
        onClick: vi.fn(),
        role: "radio",
        selected: true,
      }),
    );

    expect(html).toContain("gap-[15px]");
    expect(html).toContain("size-5");
    expect(html).toContain("border-2");
    expect(html).toContain("size-[10px]");
    expect(html).toContain("text-[16px]");
  });

  it("supports a top separator for the all-days row", () => {
    const html = renderToStaticMarkup(
      createElement(FilterOptionRow, {
        label: "Показать все дни",
        onClick: vi.fn(),
        role: "radio",
        selected: false,
        separatorPosition: "top",
        showSeparator: true,
      }),
    );

    expect(html).toContain("border-t border-app-stroke");
    expect(html).not.toContain("border-b border-app-stroke");
    expect(html).toContain("border-[1.5px]");
  });

  it("allows a wider gap between the leading icon and label", () => {
    const html = renderToStaticMarkup(
      createElement(FilterOptionRow, {
        contentGapClassName: "gap-[10px]",
        label: "Личное",
        leading: createElement("span", null, "icon"),
        onClick: vi.fn(),
        role: "checkbox",
        selected: false,
      }),
    );

    expect(html).toContain("gap-[10px]");
  });
});
