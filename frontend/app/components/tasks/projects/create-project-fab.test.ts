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
    expect(html).toContain("edit.svg");
  });
});
