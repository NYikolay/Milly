import { describe, expect, it } from "vitest";

import type { ProjectResponse } from "./types";
import {
  applyProjectArchived,
  buildProjectOverview,
  getProjectCardSummary,
  getProjectProgressText,
  removeProject,
} from "./project-overview";

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 1,
    name: "Дом",
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Синий", hex: "#007AFF" },
    progress: { total: 10, completed: 4, remaining: 6 },
    archived_at: null,
    created_at: "2026-11-01T10:00:00.000Z",
    updated_at: "2026-11-01T10:00:00.000Z",
    ...overrides,
  };
}

describe("buildProjectOverview", () => {
  it("splits active and archived projects and sums progress", () => {
    const overview = buildProjectOverview([
      project({ id: 1, name: "Дом" }),
      project({
        id: 2,
        name: "Личное",
        progress: { total: 8, completed: 3, remaining: 5 },
      }),
      project({
        id: 3,
        name: "Старое",
        archived_at: "2026-10-01T10:00:00.000Z",
        progress: { total: 20, completed: 20, remaining: 0 },
      }),
    ]);

    expect(overview.active.map((item) => item.id)).toEqual([1, 2]);
    expect(overview.archived.map((item) => item.id)).toEqual([3]);
    expect(overview.stats).toEqual({
      activeCount: 2,
      plannedTasks: 11,
      completedTasks: 20,
    });
  });

  it("returns zero stats for an empty list", () => {
    expect(buildProjectOverview([]).stats).toEqual({
      activeCount: 0,
      plannedTasks: 0,
      completedTasks: 0,
    });
  });
});

describe("getProjectCardSummary", () => {
  it("describes an empty project with a 4px marker", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 0, completed: 0, remaining: 0 } }),
      ),
    ).toEqual({
      subtitle: "Задач нет",
      progressWidth: "4px",
      progressValue: 0,
      progressMax: 1,
    });
  });

  it("describes a completed project with 100%", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 10, completed: 10, remaining: 0 } }),
      ),
    ).toEqual({
      subtitle: "Все задачи выполнены",
      progressWidth: "100%",
      progressValue: 10,
      progressMax: 10,
    });
  });

  it("pluralizes the remaining tasks and clamps the width", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 10, completed: 4, remaining: 6 } }),
      ),
    ).toMatchObject({
      subtitle: "6 задач осталось",
      progressWidth: "40%",
      progressValue: 4,
      progressMax: 10,
    });
  });

  it("hard-codes 100% when no tasks remain even if completed is inconsistent", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 10, completed: 4, remaining: 0 } }),
      ),
    ).toEqual({
      subtitle: "Все задачи выполнены",
      progressWidth: "100%",
      progressValue: 4,
      progressMax: 10,
    });
  });

  it("clamps a completed value larger than total", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 10, completed: 12, remaining: 0 } }),
      ),
    ).toEqual({
      subtitle: "Все задачи выполнены",
      progressWidth: "100%",
      progressValue: 10,
      progressMax: 10,
    });
  });

  it("uses the singular form for one task", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 2, completed: 1, remaining: 1 } }),
      ).subtitle,
    ).toBe("1 задача осталось");
  });

  it("formats the progress text", () => {
    expect(getProjectProgressText(project())).toBe("4 из 10 выполнено");
  });
});

describe("applyProjectArchived", () => {
  it("sets archived_at without mutating the input", () => {
    const current = [project({ id: 1 }), project({ id: 2 })];
    const next = applyProjectArchived(current, 1, "2026-11-10T10:00:00.000Z");

    expect(next[0].archived_at).toBe("2026-11-10T10:00:00.000Z");
    expect(current[0].archived_at).toBeNull();
  });

  it("returns the same array for an unknown project", () => {
    const current = [project({ id: 1 })];
    expect(applyProjectArchived(current, 99, null)).toBe(current);
  });
});

describe("removeProject", () => {
  it("filters the project out", () => {
    expect(removeProject([project({ id: 1 }), project({ id: 2 })], 1)).toEqual([
      expect.objectContaining({ id: 2 }),
    ]);
  });

  it("returns the same array for an unknown project", () => {
    const current = [project({ id: 1 })];
    expect(removeProject(current, 99)).toBe(current);
  });
});
