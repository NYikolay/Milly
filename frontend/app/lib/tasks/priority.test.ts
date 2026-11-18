import { describe, expect, it } from "vitest";

import { PRIORITY_OPTIONS, priorityFlagColor } from "./priority";

describe("priorityFlagColor", () => {
  it.each([
    ["urgent_important", "text-app-destructive"],
    ["important_not_urgent", "text-app-warning"],
    ["urgent_not_important", "text-app-success"],
    ["neither", "text-app-text-secondary"],
  ] as const)("colors the %s flag with %s", (priority, expected) => {
    expect(priorityFlagColor(priority)).toBe(expected);
  });

  it("assigns a distinct color to every priority", () => {
    const colors = new Set(
      PRIORITY_OPTIONS.map((option) => priorityFlagColor(option.value)),
    );

    expect(colors.size).toBe(PRIORITY_OPTIONS.length);
  });
});
