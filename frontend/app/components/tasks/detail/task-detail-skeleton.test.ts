import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { TaskDetailSkeleton } from "./task-detail-skeleton";

describe("TaskDetailSkeleton", () => {
  it("renders a busy detail skeleton", () => {
    const html = renderToStaticMarkup(createElement(TaskDetailSkeleton));
    expect(html).toContain('aria-label="Загружаем задачу"');
    expect(html).toContain('aria-busy="true"');
    expect(html.match(/h-\[51px\]/g)?.length).toBe(6);
    expect(html).toContain("rounded-[28px]");
  });

  it("renders six property rows in the view variant", () => {
    const html = renderToStaticMarkup(
      createElement(TaskDetailSkeleton, { variant: "view" }),
    );

    expect(html.match(/border-b border-app-stroke/g)?.length).toBe(5);
  });

  it("renders two input fields and five property rows in the edit variant", () => {
    const html = renderToStaticMarkup(
      createElement(TaskDetailSkeleton, { variant: "edit" }),
    );

    expect(html.match(/border-b border-app-stroke/g)?.length).toBe(4);
    expect(html.match(/rounded-\[20px\]/g)).toHaveLength(1);
    expect(html.match(/rounded-\[28px\]/g)).toHaveLength(1);
    expect(html.match(/rounded-\[25px\]/g)?.length).toBeGreaterThanOrEqual(3);
    expect(html.match(/bg-app-card/g)).toHaveLength(2);
  });
});
