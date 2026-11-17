import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { SectionHeading } from "./section-heading";

describe("SectionHeading", () => {
  it("renders the Figma section heading style", () => {
    const html = renderToStaticMarkup(
      createElement(SectionHeading, {
        id: "quick-add-title",
        children: "Быстрое создание задачи",
      }),
    );

    expect(html).toContain('id="quick-add-title"');
    expect(html).toContain("Быстрое создание задачи");
    expect(html).toContain("px-[15px]");
    expect(html).toContain("text-[16px]");
    expect(html).toContain("font-semibold");
    expect(html).toContain("leading-[19px]");
    expect(html).toContain("text-app-text-secondary");
  });
});
