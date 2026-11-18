import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { TodayProgressCard } from "./today-progress-card";

vi.mock("~/assets/icons/category_my_routines.svg?url", () => ({
  default: "category_my_routines.svg",
}));

describe("TodayProgressCard", () => {
  it("renders the default progress copy", () => {
    const html = renderToStaticMarkup(
      createElement(TodayProgressCard, { total: 6, completed: 2 }),
    );

    expect(html).toContain("Всё идёт по плану");
    expect(html).toContain("2 из 6 задач выполнено");
    expect(html).toContain('aria-valuenow="2"');
    expect(html).toContain('src="category_my_routines.svg"');
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("size-[35px]");
    expect(html).toContain("bg-app-progress-track");
    expect(html).toContain("rounded-[4px]");
    expect(html).toContain("transition-[width]");
    expect(html).toContain("motion-reduce:transition-none");
    expect(html).not.toContain("check-check.svg");
  });

  it("renders the all-completed copy and a full bar", () => {
    const html = renderToStaticMarkup(
      createElement(TodayProgressCard, { total: 20, completed: 20 }),
    );

    expect(html).toContain("На сегодня всё 🥳");
    expect(html).toContain("20 из 20 задач выполнено ✌");
    expect(html).toContain('aria-valuenow="20"');
    expect(html).toContain("width:100%");
  });
});
