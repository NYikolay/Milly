import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

const appCss = readFileSync(new URL("./app.css", import.meta.url), "utf8");

describe("app.css", () => {
  it("reserves horizontal pans for the swipe-back gesture", () => {
    expect(appCss).toMatch(/html\s*\{[^}]*touch-action:\s*pan-y;/s);
    expect(appCss).toMatch(
      /html\s*\{[^}]*touch-action:\s*pan-y pinch-zoom;/s,
    );
  });
});
