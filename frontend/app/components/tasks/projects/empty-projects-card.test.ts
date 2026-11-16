import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { EmptyProjectsCard } from "./empty-projects-card";

describe("EmptyProjectsCard", () => {
  it("renders the decorative emoji and text", () => {
    const html = renderToStaticMarkup(
      createElement(EmptyProjectsCard, {
        text: "Действующие проекты отсутствуют",
      }),
    );

    expect(html).toContain("🫠");
    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain("Действующие проекты отсутствуют");
    expect(html).toContain("bg-app-card");
    expect(html).toContain("text-app-text-secondary");
  });
});
