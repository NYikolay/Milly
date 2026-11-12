import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { BottomSheet, KeyboardSpacer } from "./bottom-sheet";

vi.mock("~/components/ui/modal", () => ({
  Modal: ({
    children,
    className,
    style,
  }: {
    children: ReactNode;
    className?: string;
    style?: Record<string, unknown>;
  }) => createElement("div", { className, style }, children),
}));

vi.mock("~/hooks/use-keyboard-viewport", () => ({
  useKeyboardViewport: () => ({
    baseHeight: 800,
    keyboardInset: 0,
    layoutInset: 300,
    viewportHeight: 500,
  }),
}));

function renderSheet(expanded: boolean) {
  return renderToStaticMarkup(
    createElement(BottomSheet, {
      open: true,
      onOpenChange: () => {},
      title: "Метки",
      children: "Контент",
      expanded,
    }),
  );
}

describe("BottomSheet", () => {
  it("anchors an expanded panel to the top so a shrunken layout viewport cannot move it", () => {
    const html = renderSheet(true);

    expect(html).toContain("top:max(15px, var(--app-inset-top))");
    expect(html).not.toContain("bottom:-300px");
  });

  it("keeps auto-height panels pinned to the bottom above the keyboard", () => {
    expect(renderSheet(false)).toContain("bottom:-300px");
  });
});

describe("KeyboardSpacer", () => {
  it("reserves the keyboard inset as a shrinkable flex item", () => {
    const html = renderToStaticMarkup(
      createElement(KeyboardSpacer, { height: 300 }),
    );

    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain('class="shrink-0"');
    expect(html).toContain('data-keyboard-spacer=""');
    expect(html).toContain("height:300px");
  });

  it("collapses to zero when the keyboard is closed", () => {
    const html = renderToStaticMarkup(
      createElement(KeyboardSpacer, { height: 0 }),
    );

    expect(html).toContain("height:0px");
  });
});
