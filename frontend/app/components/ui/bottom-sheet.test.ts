import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { useMotionValue } from "motion/react";
import { describe, expect, it, vi } from "vitest";

import {
  BottomSheet,
  BottomSheetFooter,
  KeyboardSpacer,
} from "./bottom-sheet";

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
    keyboardInset: 300,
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

  it("offsets the footer by the keyboard inset only when expanded", () => {
    expect(renderSheet(true)).toContain("--sheet-footer-offset:300px");
    expect(renderSheet(false)).toContain("--sheet-footer-offset:0px");
  });

  it("feeds the footer offset and keyboard spacer from the same offset", () => {
    const html = renderSheet(true);

    expect(html).toContain("--sheet-footer-offset:300px");
    expect(html).toContain("height:300px");
  });
});

describe("BottomSheetFooter", () => {
  it("renders a sticky layer over the scrolling body", () => {
    const html = renderToStaticMarkup(
      createElement(BottomSheetFooter, null, "Кнопка"),
    );

    expect(html).toContain("sticky");
    expect(html).toContain("z-10");
    expect(html).toContain("mt-auto");
    expect(html).toContain("-mx-[15px]");
    expect(html).not.toContain("-mb-[15px]");
    expect(html).toContain("bg-app-card");
    expect(html).toContain("pb-[15px]");
    expect(html).toContain("pt-[15px]");
    expect(html).not.toContain("bg-linear-to-t");
    expect(html).toContain("bottom:var(--sheet-footer-offset, 0px)");
    expect(html).toContain("Кнопка");
  });
});

function renderSpacer(height: number) {
  function Spacer() {
    const offset = useMotionValue(height);

    return createElement(KeyboardSpacer, { offset });
  }

  return renderToStaticMarkup(createElement(Spacer));
}

describe("KeyboardSpacer", () => {
  it("reserves the keyboard inset as a shrinkable flex item", () => {
    const html = renderSpacer(300);

    expect(html).toContain('aria-hidden="true"');
    expect(html).toContain('class="shrink-0"');
    expect(html).toContain('data-keyboard-spacer=""');
    expect(html).toContain("height:300px");
  });

  it("collapses to zero when the keyboard is closed", () => {
    const html = renderSpacer(0);

    expect(html).toContain("height:0px");
  });
});
