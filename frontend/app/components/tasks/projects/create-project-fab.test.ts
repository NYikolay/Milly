import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CreateProjectFab } from "./create-project-fab";

describe("CreateProjectFab", () => {
  it("renders the project creation FAB", () => {
    const html = renderToStaticMarkup(
      createElement(CreateProjectFab, { onClick: () => undefined }),
    );

    expect(html).toContain('aria-label="Создать проект"');
    expect(html).toContain("plus.svg");
    expect(html).toContain("bg-app-accent");
    expect(html).toContain("text-white");
    expect(html).toContain("size-6");
  });
});
