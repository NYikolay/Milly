import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { APP_TOASTER_PROPS, AppToaster } from "./app-toaster";

describe("AppToaster", () => {
  it("does not render during SSR so sonner stays client-only", () => {
    expect(renderToStaticMarkup(createElement(AppToaster))).toBe("");
  });

  it("positions toasts 14px above the bottom navigation", () => {
    expect(APP_TOASTER_PROPS.position).toBe("bottom-center");
    expect(APP_TOASTER_PROPS.offset).toEqual({
      bottom:
        "calc(max(30px, var(--app-inset-bottom)) + 79px - var(--app-toast-layout-inset, 0px))",
      left: 15,
      right: 15,
    });
    expect(APP_TOASTER_PROPS.mobileOffset).toEqual(APP_TOASTER_PROPS.offset);
  });

  it("compensates layout viewport shrinkage through a stable CSS variable", () => {
    expect(APP_TOASTER_PROPS.offset.bottom).toBe(
      "calc(max(30px, var(--app-inset-bottom)) + 79px - var(--app-toast-layout-inset, 0px))",
    );
    expect(APP_TOASTER_PROPS.mobileOffset.bottom).toBe(
      "calc(max(30px, var(--app-inset-bottom)) + 79px - var(--app-toast-layout-inset, 0px))",
    );
  });

  it("matches the Figma toast card: 62px min height, 28px radius, 16px padding and gap", () => {
    const { toast } = APP_TOASTER_PROPS.toastOptions.classNames;

    expect(toast).toContain("min-h-[62px]");
    expect(toast).toContain("rounded-[28px]");
    expect(toast).toContain("px-4");
    expect(toast).toContain("py-3");
    expect(toast).toContain("gap-4");
    expect(toast).toContain("bg-app-card");
    expect(toast).toContain("overflow-hidden");
    expect(toast).not.toContain("border-app-stroke");
  });

  it("uses the theme-aware toast shadow", () => {
    const { toast } = APP_TOASTER_PROPS.toastOptions.classNames;

    expect(toast).toContain("shadow-[var(--app-toast-shadow)]");
    expect(toast).not.toContain("rgba(0,0,0,0.2)");
  });

  it("uses the Figma typography for title and description", () => {
    const { title, description } = APP_TOASTER_PROPS.toastOptions.classNames;

    expect(title).toContain("text-[15px]");
    expect(title).toContain("font-normal");
    expect(title).toContain("leading-[1.3]");
    expect(description).toContain("text-[13px]");
    expect(description).toContain("leading-[1.4]");
    expect(description).toContain("text-app-text-secondary");
  });

  it("spreads the icon color behind each toast type", () => {
    const { success, error, warning } = APP_TOASTER_PROPS.toastOptions.classNames;

    expect(success).toContain("radial-gradient");
    expect(success).toContain("var(--app-toast-success-glow)");
    expect(error).toContain("radial-gradient");
    expect(error).toContain("var(--app-toast-error-glow)");
    expect(warning).toContain("radial-gradient");
    expect(warning).toContain("var(--app-toast-warning-glow)");
  });

  it("renders the badge glyphs for success, error and warning", () => {
    const { icons } = APP_TOASTER_PROPS;

    const success = renderToStaticMarkup(icons?.success);
    const error = renderToStaticMarkup(icons?.error);
    const warning = renderToStaticMarkup(icons?.warning);

    expect(success).toContain("bg-app-accent-soft");
    expect(success).toContain("text-app-success");
    expect(error).toContain("bg-app-accent-soft");
    expect(error).toContain("text-app-destructive");
    expect(warning).toContain("bg-app-accent-soft");
    expect(warning).toContain("text-app-warning");
  });
});
