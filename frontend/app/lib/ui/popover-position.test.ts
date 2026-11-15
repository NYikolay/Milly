import { describe, expect, it } from "vitest";

import { getPopoverPosition } from "./popover-position";

describe("getPopoverPosition", () => {
  it("opens below the anchor when there is enough space", () => {
    const position = getPopoverPosition(
      { top: 100, bottom: 140, left: 20, width: 300 },
      { width: 400, height: 800 },
      { width: 300, estimatedHeight: 348, minHeight: 53 },
    );

    expect(position).toEqual({
      top: 148,
      left: 20,
      width: 300,
      maxHeight: 637,
      placement: "below",
    });
  });

  it("flips above the anchor when there is not enough space below", () => {
    const position = getPopoverPosition(
      { top: 600, bottom: 640, left: 20, width: 300 },
      { width: 400, height: 800 },
      { width: 300, estimatedHeight: 348, minHeight: 53 },
    );

    expect(position.placement).toBe("above");
    expect(position.top).toBe(244);
    expect(position.maxHeight).toBe(577);
  });

  it("clamps the right edge to the viewport gutter", () => {
    const position = getPopoverPosition(
      { top: 100, bottom: 140, left: 380, width: 300 },
      { width: 400, height: 800 },
      { width: 300, estimatedHeight: 348, minHeight: 53 },
    );

    expect(position.left).toBe(85);
  });

  it("shrinks the width to fit a narrow viewport", () => {
    const position = getPopoverPosition(
      { top: 100, bottom: 140, left: 0, width: 336 },
      { width: 320, height: 800 },
      { width: 336, estimatedHeight: 348, minHeight: 53 },
    );

    expect(position.width).toBe(290);
    expect(position.left).toBe(15);
  });

  it("keeps maxHeight at least minHeight when space is tight", () => {
    const position = getPopoverPosition(
      { top: 20, bottom: 40, left: 20, width: 300 },
      { width: 400, height: 100 },
      { width: 300, estimatedHeight: 348, minHeight: 53 },
    );

    expect(position.maxHeight).toBe(53);
  });
});
