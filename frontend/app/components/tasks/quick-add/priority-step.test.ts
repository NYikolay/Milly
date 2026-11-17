import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { PriorityStep } from "./priority-step";

describe("PriorityStep", () => {
  it("renders all four priorities and marks the selected one", () => {
    const html = renderToStaticMarkup(
      createElement(PriorityStep, {
        value: "important_not_urgent",
        onChange: () => {},
        onApply: () => {},
      }),
    );

    expect(html).toContain("Срочные и важные");
    expect(html).toContain("Важные, но не срочные");
    expect(html).toContain("Срочные, но не важные");
    expect(html).toContain("Не срочные и не важные");
    expect(html.match(/aria-checked="true"/g)).toHaveLength(1);
    expect(html).toContain("Применить");
  });

  it("fills the expanded sheet and pins the apply action to the bottom", () => {
    const html = renderToStaticMarkup(
      createElement(PriorityStep, {
        value: "important_not_urgent",
        onChange: () => {},
        onApply: () => {},
      }),
    );

    expect(html).toContain("flex flex-1 flex-col");
    expect(html).toContain("sticky z-10 mt-auto");
  });

  it("uses a 15px gap and draws dividers only under the text", () => {
    const html = renderToStaticMarkup(
      createElement(PriorityStep, {
        value: "important_not_urgent",
        onChange: () => {},
        onApply: () => {},
      }),
    );

    expect(html).toContain("gap-[15px]");
    expect(html).not.toContain("gap-[10px]");
    expect(html).toContain("text-[16px]");
    expect(html.match(/h-\[52px\]/g)).toHaveLength(3);
    expect(html.match(/h-\[51px\]/g)).toHaveLength(1);
    expect(html).not.toMatch(/<button[^>]*border-b/);
    expect(html.match(/border-b border-app-stroke/g)).toHaveLength(3);
  });

  it("marks the controlled value as selected", () => {
    const html = renderToStaticMarkup(
      createElement(PriorityStep, {
        value: "urgent_important",
        onChange: () => {},
        onApply: () => {},
      }),
    );

    expect(html.match(/aria-checked="true"/g)).toHaveLength(1);
    expect(html).toContain("Срочные и важные");
  });
});
