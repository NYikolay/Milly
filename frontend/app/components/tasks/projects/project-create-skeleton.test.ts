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
    expect(html).toContain("h-[279px] w-full rounded-[28px]");
    expect(html).toContain("minmax(38px,1fr)");
    expect(html).toContain("minmax(35px,1fr)");
    expect(html.match(/size-10 rounded-full/g)?.length).toBe(10);
    expect(html.match(/size-\[35px\] rounded-full/g)?.length).toBe(22);
    expect(html).toContain("h-[50px] w-full rounded-[28px]");
    expect(html.match(/pt-\[15px\]/g)?.length).toBe(4);
  });

  it("labels the edit skeleton", () => {
    const html = renderToStaticMarkup(
      createElement(ProjectCreateSkeleton, { mode: "edit" }),
    );

    expect(html).toContain('aria-label="Загружаем проект"');
  });
});
