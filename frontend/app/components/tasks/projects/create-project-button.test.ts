import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CreateProjectButton } from "./create-project-button";

describe("CreateProjectButton", () => {
  it("renders the active create action", () => {
    const html = renderToStaticMarkup(
      createElement(CreateProjectButton, { onCreate: () => {} }),
    );

    expect(html).toContain("Создать проект");
    expect(html).not.toContain('aria-disabled="true"');
    expect(html).toContain("bg-app-card");
    expect(html).toContain("text-app-accent");
    expect(html).toContain("focus-visible:outline-app-accent");
    expect(html).not.toContain("dark:");
  });
});
