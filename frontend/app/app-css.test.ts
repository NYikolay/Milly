import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

const appCss = readFileSync(new URL("./app.css", import.meta.url), "utf8");

describe("app.css", () => {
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
});
