import { describe, expect, it } from "vitest";

import {
  DEFAULT_PROJECT_ICON_KEY,
  getProjectIcon,
  NO_PROJECT_ICON,
  PROJECT_ICON_OPTIONS,
} from "./project-icons";

describe("project icons", () => {
  it("maps a known icon name to the projects-icons asset", () => {
    expect(getProjectIcon("book")).toContain("book.svg");
    expect(getProjectIcon("file-music")).toContain("file-music.svg");
  });

  it("maps the leaf project icon", () => {
    expect(getProjectIcon("leaf")).toContain("leaf.svg");
  });

  it("exposes the no-project asset separately from the fallback", () => {
    expect(NO_PROJECT_ICON).toContain("no-project.svg");
    expect(getProjectIcon(null)).toContain("file.svg");
    expect(getProjectIcon("")).toBe(getProjectIcon(null));
    expect(getProjectIcon("missing-icon")).toBe(getProjectIcon(null));
  });
});

describe("PROJECT_ICON_OPTIONS", () => {
  it("contains all 22 project icons in a stable, unique order", () => {
    const keys = PROJECT_ICON_OPTIONS.map((option) => option.key);

    expect(keys).toHaveLength(22);
    expect(new Set(keys).size).toBe(22);
    expect(keys.slice(0, 2)).toEqual(["book", "briefcase"]);
    expect(PROJECT_ICON_OPTIONS[0]?.label).toBe("Книга");
    expect(PROJECT_ICON_OPTIONS[1]?.label).toBe("Портфель");
    expect(keys).toContain(DEFAULT_PROJECT_ICON_KEY);
  });
});
