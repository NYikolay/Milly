import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { HomeSkeleton } from "./home-skeleton";

describe("HomeSkeleton", () => {
  it("mirrors the refreshed home dashboard structure with shimmering blocks", () => {
    const html = renderToStaticMarkup(createElement(HomeSkeleton));

    expect(html).toContain('aria-busy="true"');
    expect(html).toContain('aria-label="Загружаем главный экран"');
    expect(html).toContain("skeleton-shimmer");
    expect(html).toContain("px-4");
    expect(html).toContain("size-[45px]");
    expect(html).toContain("size-[40px]");
    expect(html).toContain("rounded-[28px]");
    expect(html).toContain("gap-[10px]");
    expect(html).toContain("h-[19px]");
    expect(html).toContain("h-[21px]");
    expect(html).toContain("flex-wrap");
    expect(html).toContain("h-[30px]");
    expect(html).toContain("size-[35px]");
    expect(html).toContain("h-[67px]");
    expect(html).not.toContain("h-[104px]");
    expect(html).not.toContain("h-[45px]");
    expect(html).not.toContain("h-[50px]");
  });

  it("does not expose greeting or progress copy", () => {
    const html = renderToStaticMarkup(createElement(HomeSkeleton));

    expect(html).not.toContain("Привет");
    expect(html).not.toContain("Всё идёт по плану");
    expect(html).not.toContain("Чем займёмся?");
    expect(html).not.toContain("FAQ");
  });
});
