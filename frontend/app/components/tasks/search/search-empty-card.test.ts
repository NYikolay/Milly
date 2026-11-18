import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { SearchEmptyCard } from "./search-empty-card";

describe("SearchEmptyCard", () => {
  it("renders the Figma empty card", () => {
    const html = renderToStaticMarkup(createElement(SearchEmptyCard));

    expect(html).toContain("min-h-[150px]");
    expect(html).toContain("rounded-[28px] bg-app-card");
    expect(html).toContain("min-h-[92px]");
    expect(html).toContain("К сожалению задач не найдено");
    expect(html).toContain("😔");
  });
});
