import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

const appCss = readFileSync(new URL("./app.css", import.meta.url), "utf8");

function cssBlock(selector: string): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  return (
    appCss.match(new RegExp(`${escaped}\\s*\\{([\\s\\S]*?)\\n\\}`))?.[1] ?? ""
  );
}

describe("app.css", () => {
  it("uses the refreshed light palette", () => {
    const light = cssBlock(":root");

    expect(light).toContain("--app-text-secondary: #7a7d83;");
    expect(light).toContain("--app-hint: #99999D;");
    expect(light).toContain("--app-stroke-active: #c7c7cc;");
    expect(light).toContain("--app-track: #eaeaf0;");
    expect(light).toContain("--app-progress-track: #eaeaf0;");
    expect(light).toContain("--app-tab-inactive: rgba(60, 60, 67, 0.6);");
    expect(light).toContain("--app-nav-bg: rgba(255, 255, 255, 0.72);");
    expect(light).toContain(
      "--app-nav-shadow: 0 10px 30px rgba(15, 23, 42, 0.08);",
    );
    expect(light).toContain("--app-success: #22a34a;");
    expect(light).toContain("--app-warning: #d99a00;");
  });

  it("keeps the dark palette values intact", () => {
    const dark = cssBlock(':root[data-app-theme="dark"]');

    expect(dark).toContain("--app-text-secondary: #848487;");
    expect(dark).toContain("--app-hint: #a2acb0;");
    expect(dark).toContain("--app-stroke-active: #31373f;");
    expect(dark).toContain("--app-track: #303033;");
    expect(dark).toContain("--app-progress-track: #2E2E30;");
    expect(dark).toContain("--app-tab-inactive: rgba(255, 255, 255, 0.6);");
    expect(dark).toContain("--app-success: #32e55e;");
    expect(dark).toContain("--app-warning: #ffd21e;");
  });

  it("defines paired light and dark calendar tokens", () => {
    const light = cssBlock(":root");
    const dark = cssBlock(':root[data-app-theme="dark"]');

    expect(light).toContain("--app-faint: #c7c7cc;");
    expect(light).toContain("--app-calendar-cell-bg: #eef1f7;");
    expect(light).toContain("--app-calendar-cell-border: #e1e5ee;");
    expect(light).toContain("--app-calendar-weekday: #6b6e75;");
    expect(light).toContain("--app-calendar-active-bg: #2f6be6;");
    expect(light).toContain("--app-calendar-active-text: #ffffff;");
    expect(light).toContain(
      "--app-calendar-shadow: 0 0 33px 13px rgba(15, 23, 42, 0.06);",
    );
    expect(light).toContain(
      "--app-popover-shadow: 0 12px 40px rgba(15, 23, 42, 0.16);",
    );
    expect(light).toContain(
      "--app-toast-shadow: 0 8px 10px rgba(15, 23, 42, 0.1)",
    );

    expect(dark).toContain("--app-faint: #2e2e30;");
    expect(dark).toContain("--app-calendar-cell-bg: #232327;");
    expect(dark).toContain("--app-calendar-cell-border: #2e2e34;");
    expect(dark).toContain("--app-calendar-weekday: #9a9aa1;");
    expect(dark).toContain("--app-calendar-active-bg: #2f6be6;");
    expect(dark).toContain("--app-calendar-active-text: #ffffff;");
    expect(dark).toContain(
      "--app-calendar-shadow: 0 0 33px 13px rgba(56, 56, 56, 0.25);",
    );
    expect(dark).toContain(
      "--app-popover-shadow: 0 12px 40px rgba(0, 0, 0, 0.25);",
    );
    expect(dark).toContain("--app-toast-shadow: 0 8px 10px rgba(0, 0, 0, 0.2)");
    expect(appCss).not.toContain("--app-calendar-cell-shadow");
  });

  it("matches the Figma dark bottom-navigation tokens", () => {
    expect(appCss).toMatch(
      /--app-tab-inactive:\s*rgba\(255,\s*255,\s*255,\s*0\.6\);/,
    );
    expect(appCss).toMatch(/--app-tab-accent:\s*#387aff;/i);
    expect(appCss).toMatch(/--app-nav-bg:\s*rgba\(46,\s*46,\s*48,\s*0\.6\);/);
    expect(appCss).toMatch(
      /--app-nav-shadow:\s*0 6px 18\.9px rgba\(0,\s*0,\s*0,\s*0\.1\);/,
    );
  });

  it("matches the Figma dark daily progress track", () => {
    expect(appCss).toMatch(
      /:root\[data-app-theme="dark"\]\s*\{[\s\S]*?--app-progress-track:\s*#2e2e30;/i,
    );
  });

  it("renders the navbar as a blurred translucent capsule without glass sheen", () => {
    const navRule = appCss.match(/\.nav-capsule\s*\{([^}]*)\}/s)?.[1] ?? "";

    expect(navRule).toContain("background: var(--app-nav-bg);");
    expect(navRule).toMatch(/backdrop-filter:\s*blur\(28px\);/);
    expect(navRule).toContain("box-shadow: var(--app-nav-shadow);");
    expect(navRule).not.toContain("saturate");
    expect(navRule).not.toContain("radial-gradient");
    expect(navRule).not.toContain("inset");
    expect(appCss).not.toMatch(/\.nav-capsule::before/);
  });

  it("reserves horizontal pans for the swipe-back gesture", () => {
    expect(appCss).toMatch(/html\s*\{[^}]*touch-action:\s*pan-y;/s);
    expect(appCss).toMatch(
      /html\s*\{[^}]*touch-action:\s*pan-y pinch-zoom;/s,
    );
  });

  it("removes the iOS tap highlight", () => {
    expect(cssBlock("*")).toContain(
      "-webkit-tap-highlight-color: transparent;",
    );
  });
});
