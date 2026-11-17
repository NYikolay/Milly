import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { SwipeBackIndicator } from "./swipe-back-indicator";

describe("SwipeBackIndicator", () => {
  it("renders the circular arrow badge", () => {
    const html = renderToStaticMarkup(createElement(SwipeBackIndicator));

    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain("size-11");
    expect(html).toContain("rounded-full");
    expect(html).toContain("bg-app-icon-button");
    expect(html).toContain("text-app-icon");
    expect(html).toContain("mask-image");
  });

  it("merges an external className", () => {
    const html = renderToStaticMarkup(
      createElement(SwipeBackIndicator, { className: "opacity-100" }),
    );

    expect(html).toContain("opacity-100");
    expect(html).toContain("size-11");
  });
});
