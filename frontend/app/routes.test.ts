import { describe, expect, it } from "vitest";

import routeConfig from "./routes";

const OCCURRENCE_PATHS = [
  "tasks/series/:seriesId/occurrences/:occurrenceOn",
  "tasks/series/:seriesId/occurrences/:occurrenceOn/edit",
  "tasks/series/:seriesId/occurrences/:occurrenceOn/reminders",
  "tasks/series/:seriesId/occurrences/:occurrenceOn/priority",
  "tasks/series/:seriesId/occurrences/:occurrenceOn/project",
  "tasks/series/:seriesId/occurrences/:occurrenceOn/labels",
];

describe("routes.ts occurrence ordering", () => {
  it("registers every occurrence route before tasks/:id", () => {
    const layout = routeConfig.find((entry) => Array.isArray(entry.children));
    const paths = layout?.children?.map((child) => child.path) ?? [];
    const taskDetailIndex = paths.indexOf("tasks/:id");

    expect(taskDetailIndex).toBeGreaterThan(-1);

    for (const path of OCCURRENCE_PATHS) {
      const occurrenceIndex = paths.indexOf(path);

      expect(occurrenceIndex).toBeGreaterThan(-1);
      expect(occurrenceIndex).toBeLessThan(taskDetailIndex);
    }
  });
});
