import { describe, expect, it } from "vitest";

import type { ProjectResponse } from "./types";

import { filterProjectsByName } from "./project-search";

const project: ProjectResponse = {
  id: 10,
  name: "Личное",
  description: null,
  icon: "book",
  color: { id: 4, slug: "green", name: "Зелёный", hex: "#16A34A" },
  progress: { total: 0, completed: 0, remaining: 0 },
  archived_at: null,
  created_at: "2026-11-06T09:00:00Z",
  updated_at: "2026-11-06T09:00:00Z",
};

describe("filterProjectsByName", () => {
  it("filters case-insensitively and trims spaces", () => {
    expect(filterProjectsByName([project], "лич")).toHaveLength(1);
    expect(filterProjectsByName([project], "ЛИЧ")).toHaveLength(1);
    expect(filterProjectsByName([project], "дом")).toHaveLength(0);
    expect(filterProjectsByName([project], "  ")).toHaveLength(1);
  });
});
