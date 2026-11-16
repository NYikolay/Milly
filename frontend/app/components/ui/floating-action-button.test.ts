import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { FloatingActionButton } from "./floating-action-button";

describe("FloatingActionButton", () => {
  it("renders the circular fixed action with safe-area positioning", () => {
    const html = renderToStaticMarkup(
      createElement(FloatingActionButton, {
        ariaLabel: "Создать проект",
        iconSrc: "/edit.svg",
        onClick: () => undefined,
      }),
    );

    expect(html).toContain('aria-label="Создать проект"');
    expect(html).toContain("fixed inset-x-0");
    expect(html).toContain("size-[50px]");
    expect(html).toContain("rounded-full");
    expect(html).toContain("bg-app-accent");
    expect(html).toContain("text-white");
    expect(html).toContain("calc(max(30px, var(--app-inset-bottom)) + 80px)");
    expect(html).toContain("max-w-md");
    expect(html).toContain("justify-end px-4");
  });

  it("is inert when hidden", () => {
    const html = renderToStaticMarkup(
      createElement(FloatingActionButton, {
        ariaLabel: "Создать проект",
        hidden: true,
        iconSrc: "/edit.svg",
        onClick: () => undefined,
      }),
    );

    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain("inert");
    expect(html).toContain("opacity-0");
  });
});
