import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { APP_TOASTER_PROPS, AppToaster } from "./app-toaster";

describe("AppToaster", () => {
  it("does not render during SSR so sonner stays client-only", () => {
    expect(renderToStaticMarkup(createElement(AppToaster))).toBe("");
  });

  it("positions toasts at the top with 15px edge offsets", () => {
    expect(APP_TOASTER_PROPS.position).toBe("top-center");
    expect(APP_TOASTER_PROPS.offset).toEqual({
      top: "max(15px, var(--app-inset-top))",
      left: 15,
      right: 15,
    });
    expect(APP_TOASTER_PROPS.mobileOffset).toEqual(APP_TOASTER_PROPS.offset);
  });

  it("keeps a 20px radius, 15px padding and 10px icon gap", () => {
    const { toast } = APP_TOASTER_PROPS.toastOptions.classNames;

    expect(toast).toContain("rounded-[20px]");
    expect(toast).toContain("p-[15px]");
    expect(toast).toContain("gap-[10px]");
  });
});
