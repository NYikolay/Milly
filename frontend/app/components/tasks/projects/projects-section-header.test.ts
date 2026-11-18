import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectsSectionHeader } from "./projects-section-header";

describe("ProjectsSectionHeader", () => {
  it("renders the show-all action when a count is provided", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectsSectionHeader, {
        title: "Мои проекты",
        showAllCount: 5,
        onShowAll: () => undefined,
      }),
    );

    expect(html).toContain("Мои проекты");
    expect(html).toContain("Посмотреть все (5)");
    expect(html).toContain('aria-label="Посмотреть все проекты: 5"');
    expect(html).toContain("focus-visible:outline-app-accent");
    expect(html).toContain("text-[16px]");
    expect(html).toContain("leading-[19px]");
  });

  it("renders only the title without a count", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectsSectionHeader, { title: "Проекты" }),
    );

    expect(html).toContain("Проекты");
    expect(html).not.toContain("Посмотреть все");
  });

  it("omits the action when the handler is missing", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectsSectionHeader, {
        title: "Проекты",
        showAllCount: 5,
      }),
    );

    expect(html).not.toContain("Посмотреть все");
  });
});
