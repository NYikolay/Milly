import { describe, expect, it } from "vitest";

import { getProjectMenuPosition } from "./project-menu-position";

const trigger = {
  top: 100,
  right: 300,
  bottom: 120,
  left: 280,
  width: 20,
  height: 20,
  x: 280,
  y: 100,
  toJSON: () => ({}),
} as DOMRect;

const menu = { width: 177, height: 114 };

describe("getProjectMenuPosition", () => {
  it("opens below and right-aligned to the trigger", () => {
    expect(
      getProjectMenuPosition(trigger, { width: 412, height: 800 }, menu),
    ).toEqual({ top: 124, left: 123 });
  });

  it("clamps to the viewport margins", () => {
    expect(
      getProjectMenuPosition(
        { ...trigger, left: 0, right: 10, x: 0 } as DOMRect,
        { width: 320, height: 800 },
        menu,
      ),
    ).toEqual({ top: 124, left: 16 });
  });

  it("opens above when there is no room below", () => {
    expect(
      getProjectMenuPosition(
        { ...trigger, top: 700, bottom: 720, y: 700 } as DOMRect,
        { width: 412, height: 800 },
        menu,
      ),
    ).toEqual({ top: 582, left: 123 });
  });
});
