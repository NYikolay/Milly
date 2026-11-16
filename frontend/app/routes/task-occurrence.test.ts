import { createElement, type ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routeState = vi.hoisted(() => ({
  params: { seriesId: "7", occurrenceOn: "2026-11-06" } as Record<
    string,
    string | undefined
  >,
  detailTarget: undefined as unknown,
  detailMode: undefined as string | undefined,
  editTarget: undefined as unknown,
  priorityTarget: undefined as unknown,
  projectTarget: undefined as unknown,
  labelsTarget: undefined as unknown,
  remindersTarget: undefined as unknown,
}));

vi.mock("react-router", () => ({
  useParams: () => routeState.params,
}));

vi.mock("~/components/tasks/detail/task-detail-screen", () => ({
  TaskDetailScreen: ({
    target,
    mode,
  }: {
    target: unknown;
    mode: string;
  }) => {
    routeState.detailTarget = target;
    routeState.detailMode = mode;

    return createElement("div", null, `DETAIL:${mode}`);
  },
}));

vi.mock("./task-priority", () => ({
  TaskPriorityScreen: ({ target }: { target: unknown }) => {
    routeState.priorityTarget = target;

    return createElement("div", null, "PRIORITY");
  },
}));

vi.mock("./task-project", () => ({
  TaskProjectScreen: ({ target }: { target: unknown }) => {
    routeState.projectTarget = target;

    return createElement("div", null, "PROJECT");
  },
}));

vi.mock("./task-labels", () => ({
  TaskLabelsScreen: ({ target }: { target: unknown }) => {
    routeState.labelsTarget = target;

    return createElement("div", null, "LABELS");
  },
}));

vi.mock("./task-reminders", () => ({
  TaskRemindersScreen: ({ target }: { target: unknown }) => {
    routeState.remindersTarget = target;

    return createElement("div", null, "REMINDERS");
  },
}));

import TaskOccurrenceDetail from "./task-occurrence-detail";
import TaskOccurrenceEdit from "./task-occurrence-edit";
import TaskOccurrenceLabels from "./task-occurrence-labels";
import TaskOccurrencePriority from "./task-occurrence-priority";
import TaskOccurrenceProject from "./task-occurrence-project";
import TaskOccurrenceReminders from "./task-occurrence-reminders";

const OCCURRENCE_TARGET = {
  kind: "occurrence",
  seriesId: 7,
  occurrenceOn: "2026-11-06",
};

function render(component: () => ReactElement): string {
  return renderToStaticMarkup(createElement(component));
}

describe("occurrence routes", () => {
  beforeEach(() => {
    routeState.params = { seriesId: "7", occurrenceOn: "2026-11-06" };
    routeState.detailTarget = undefined;
    routeState.detailMode = undefined;
    routeState.editTarget = undefined;
    routeState.priorityTarget = undefined;
    routeState.projectTarget = undefined;
    routeState.labelsTarget = undefined;
    routeState.remindersTarget = undefined;
  });

  it("renders the shared detail screen in view mode", () => {
    expect(render(TaskOccurrenceDetail)).toContain("DETAIL:view");
    expect(routeState.detailTarget).toEqual(OCCURRENCE_TARGET);
  });

  it("renders the shared detail screen in edit mode", () => {
    expect(render(TaskOccurrenceEdit)).toContain("DETAIL:edit");
    expect(routeState.detailTarget).toEqual(OCCURRENCE_TARGET);
    expect(routeState.detailMode).toBe("edit");
  });

  it("renders the shared priority screen", () => {
    expect(render(TaskOccurrencePriority)).toContain("PRIORITY");
    expect(routeState.priorityTarget).toEqual(OCCURRENCE_TARGET);
  });

  it("renders the shared project screen", () => {
    expect(render(TaskOccurrenceProject)).toContain("PROJECT");
    expect(routeState.projectTarget).toEqual(OCCURRENCE_TARGET);
  });

  it("renders the shared labels screen", () => {
    expect(render(TaskOccurrenceLabels)).toContain("LABELS");
    expect(routeState.labelsTarget).toEqual(OCCURRENCE_TARGET);
  });

  it("renders the shared reminders screen", () => {
    expect(render(TaskOccurrenceReminders)).toContain("REMINDERS");
    expect(routeState.remindersTarget).toEqual(OCCURRENCE_TARGET);
  });

  it("passes null targets for invalid series params without a request", () => {
    routeState.params = { seriesId: "abc", occurrenceOn: "2026-11-06" };

    render(TaskOccurrenceDetail);
    render(TaskOccurrenceEdit);
    render(TaskOccurrencePriority);
    render(TaskOccurrenceProject);
    render(TaskOccurrenceLabels);
    render(TaskOccurrenceReminders);

    expect(routeState.detailTarget).toBeNull();
    expect(routeState.priorityTarget).toBeNull();
    expect(routeState.projectTarget).toBeNull();
    expect(routeState.labelsTarget).toBeNull();
    expect(routeState.remindersTarget).toBeNull();
  });

  it("passes null targets for invalid occurrence dates", () => {
    routeState.params = { seriesId: "7", occurrenceOn: "2026-02-31" };

    render(TaskOccurrenceDetail);
    render(TaskOccurrencePriority);

    expect(routeState.detailTarget).toBeNull();
    expect(routeState.priorityTarget).toBeNull();
  });
});
