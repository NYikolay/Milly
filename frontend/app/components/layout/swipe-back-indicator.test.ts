import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import chevronLeftIcon from "~/assets/icons/chevron-left.svg";

import { SwipeBackIndicator } from "./swipe-back-indicator";

describe("SwipeBackIndicator", () => {
  it("renders the circular arrow badge", () => {
    const html = renderToStaticMarkup(createElement(SwipeBackIndicator));
    const decodedHtml = html.replaceAll("&#x27;", "'");
    const classNames =
      html.match(/class="([^"]*)"/)?.[1].split(" ") ?? [];

    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain("size-11");
    expect(html).toContain("rounded-full");
    expect(classNames).toContain("bg-app-icon-button");
    expect(classNames).toContain("text-app-icon");
    expect(html).toContain("mask-image");
    expect(decodedHtml).toContain(chevronLeftIcon);
  });

  it("merges an external className", () => {
    const html = renderToStaticMarkup(
      createElement(SwipeBackIndicator, { className: "opacity-100" }),
    );

    expect(html).toContain("opacity-100");
    expect(html).toContain("size-11");
  });
});
