import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectCreateSkeleton } from "./project-create-skeleton";

describe("ProjectCreateSkeleton", () => {
  it("renders a loading status with the creation layout", () => {
    const html = renderToStaticMarkup(createElement(ProjectCreateSkeleton));

    expect(html).toContain('role="status"');
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('aria-label="Загружаем создание проекта"');
    expect(html).toContain("h-[50px]");
    expect(html).toContain("h-[279px]");
  });

  it("labels the edit skeleton", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectCreateSkeleton, { mode: "edit" }),
    );

    expect(html).toContain('aria-label="Загружаем проект"');
  });
});
