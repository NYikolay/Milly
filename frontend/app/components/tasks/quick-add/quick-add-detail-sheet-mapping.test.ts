import { createElement } from "react";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ProjectResponse } from "~/lib/projects/types";
import { createQuickTaskDefaults } from "~/lib/tasks/quick-task-schema";
import type { QuickTaskDraft } from "~/lib/tasks/quick-task-schema";
import { createPresetRepeat } from "~/lib/tasks/repeat";
import type { ScheduleStepProps } from "~/components/tasks/schedule/schedule-step";

import { QuickAddDetailSheet } from "./quick-add-detail-sheet";
import type { QuickAddStep } from "./quick-add-step";
import type { LabelsStepProps } from "./labels-step";
import type { PriorityStepProps } from "./priority-step";
import type { ProjectStepProps } from "./project-step";
import type { RemindersStepProps } from "./reminders-step";

type CapturedLabels = Pick<
  LabelsStepProps,
  "selectedIds" | "onChange" | "onApply"
>;
type CapturedProject = Pick<
  ProjectStepProps,
  | "projects"
  | "selectedId"
  | "isLoading"
  | "isError"
  | "onRetry"
  | "onChange"
  | "onApply"
>;
type CapturedPriority = Pick<
  PriorityStepProps,
  "value" | "onChange" | "onApply"
>;
type CapturedSchedule = Pick<
  ScheduleStepProps,
  "value" | "onChange" | "onApply" | "step" | "onStepChange"
>;
type CapturedReminders = Pick<
  RemindersStepProps,
  "value" | "amountInput" | "onChange" | "onAmountInputChange" | "onApply"
>;

const captured = vi.hoisted(() => ({
  labels: null as CapturedLabels | null,
  project: null as CapturedProject | null,
  priority: null as CapturedPriority | null,
  schedule: null as CapturedSchedule | null,
  reminders: null as CapturedReminders | null,
}));

vi.mock("~/components/ui/bottom-sheet", () => ({
  BottomSheet: (props: { children?: ReactNode }) => props.children ?? null,
  BottomSheetAction: () => null,
}));

vi.mock("~/providers/telegram-provider", () => ({
  useTelegram: () => ({
    haptics: {
      selection: () => {},
    },
  }),
}));

vi.mock("./labels-step", () => ({
  LabelsStep: (props: LabelsStepProps) => {
    captured.labels = props;
    return null;
  },
}));

vi.mock("./project-step", () => ({
  ProjectStep: (props: ProjectStepProps) => {
    captured.project = props;
    return null;
  },
}));

vi.mock("./priority-step", () => ({
  PriorityStep: (props: PriorityStepProps) => {
    captured.priority = props;
    return null;
  },
}));

vi.mock("~/components/tasks/schedule/schedule-step", () => ({
  ScheduleStep: (props: ScheduleStepProps) => {
    captured.schedule = props;
    return null;
  },
}));

vi.mock("./reminders-step", () => ({
  RemindersStep: (props: RemindersStepProps) => {
    captured.reminders = props;
    return null;
  },
}));

const now = new Date("2026-11-06T10:00:00Z");

function createValues(
  overrides: Partial<QuickTaskDraft> = {},
): QuickTaskDraft {
  return { ...createQuickTaskDefaults(now, "UTC"), ...overrides };
}

function renderSheet(
  step: QuickAddStep,
  draft: QuickTaskDraft,
  amountInput = "1",
  projects: ProjectResponse[] = [],
  projectStatus: { isLoading?: boolean; isError?: boolean } = {},
) {
  const onPatch = vi.fn<(patch: Partial<QuickTaskDraft>) => void>();
  const onApply = vi.fn<(patch: Partial<QuickTaskDraft>) => void>();
  const onAmountInputChange = vi.fn<(value: string) => void>();
  const onRetryProjects = vi.fn<() => void>();

  renderToStaticMarkup(
    createElement(QuickAddDetailSheet, {
      step,
      values: draft,
      amountInput,
      labels: [],
      isLabelsLoading: false,
      isLabelsError: false,
      onRetryLabels: () => {},
      projects,
      isProjectsLoading: projectStatus.isLoading ?? false,
      isProjectsError: projectStatus.isError ?? false,
      onRetryProjects,
      now,
      timeZone: "UTC",
      onClose: () => {},
      onPatch,
      onAmountInputChange,
      onApply,
    }),
  );

  return { onPatch, onApply, onAmountInputChange, onRetryProjects };
}

function capturedStep<T>(value: T | null): T {
  if (value === null) {
    throw new Error("step props were not captured");
  }

  return value;
}

beforeEach(() => {
  captured.labels = null;
  captured.project = null;
  captured.priority = null;
  captured.schedule = null;
  captured.reminders = null;
});

describe("QuickAddDetailSheet step mapping", () => {
  it("maps labels step props and callbacks to the draft patch", () => {
    const { onPatch, onApply } = renderSheet(
      "labels",
      createValues({ labelIds: [1, 2] }),
    );
    const labels = capturedStep(captured.labels);

    expect(labels.selectedIds).toEqual([1, 2]);

    labels.onChange([3, 4]);
    expect(onPatch).toHaveBeenLastCalledWith({ labelIds: [3, 4] });

    labels.onApply([5]);
    expect(onApply).toHaveBeenLastCalledWith({ labelIds: [5] });
  });

  it("maps project step props and callbacks to the draft patch", () => {
    const project: ProjectResponse = {
      id: 10,
      name: "Личное",
      description: null,
      icon: "leaf",
      color: { id: 4, slug: "green", name: "Зелёный", hex: "#16A34A" },
      progress: { total: 0, completed: 0, remaining: 0 },
      archived_at: null,
      created_at: "2026-11-06T09:00:00Z",
      updated_at: "2026-11-06T09:00:00Z",
    };
    const { onPatch, onApply } = renderSheet(
      "project",
      createValues({ projectId: 10 }),
      "1",
      [project],
    );
    const step = capturedStep(captured.project);

    expect(step.selectedId).toBe(10);
    expect(step.projects).toEqual([project]);

    step.onChange(11);
    expect(onPatch).toHaveBeenLastCalledWith({ projectId: 11 });

    step.onApply(null);
    expect(onApply).toHaveBeenLastCalledWith({ projectId: null });
  });

  it("passes project loading, error and retry props through", () => {
    renderSheet("project", createValues(), "1", [], { isLoading: true });
    const loading = capturedStep(captured.project);

    expect(loading.isLoading).toBe(true);
    expect(loading.isError).toBe(false);

    const { onRetryProjects } = renderSheet(
      "project",
      createValues(),
      "1",
      [],
      { isError: true },
    );
    const error = capturedStep(captured.project);

    expect(error.isLoading).toBe(false);
    expect(error.isError).toBe(true);

    error.onRetry();
    expect(onRetryProjects).toHaveBeenCalledTimes(1);
  });

  it("maps priority step props and callbacks to the draft patch", () => {
    const { onPatch, onApply } = renderSheet(
      "priority",
      createValues({ priority: "urgent_important" }),
    );
    const priority = capturedStep(captured.priority);

    expect(priority.value).toBe("urgent_important");

    priority.onChange("neither");
    expect(onPatch).toHaveBeenLastCalledWith({ priority: "neither" });

    priority.onApply("urgent_not_important");
    expect(onApply).toHaveBeenLastCalledWith({
      priority: "urgent_not_important",
    });
  });

  it("maps the schedule step draft and partial changes without undefined keys", () => {
    const weekly = createPresetRepeat("week");
    const { onPatch, onApply } = renderSheet(
      "due",
      createValues({
        dueDate: "2026-11-07",
        dueTime: "09:30",
        allDay: true,
        repeat: weekly,
        deadlineEnabled: true,
        deadlineDate: "2026-11-08",
        deadlineTime: "12:00",
      }),
    );
    const schedule = capturedStep(captured.schedule);

    expect(schedule.value).toEqual({
      dueDate: "2026-11-07",
      dueTime: "09:30",
      allDay: true,
      repeat: weekly,
      deadlineEnabled: true,
      deadlineDate: "2026-11-08",
      deadlineTime: "12:00",
    });
    expect(schedule.step).toBe("date");
    expect(schedule.onStepChange).toBeTypeOf("function");

    schedule.onChange({ dueTime: "10:00" });
    expect(onPatch).toHaveBeenLastCalledWith({ dueTime: "10:00" });
    expect(Object.keys(onPatch.mock.calls.at(-1)?.[0] ?? {})).toEqual([
      "dueTime",
    ]);

    schedule.onChange({ dueDate: "2026-11-08" });
    expect(onPatch).toHaveBeenLastCalledWith({ dueDate: "2026-11-08" });
    expect(Object.keys(onPatch.mock.calls.at(-1)?.[0] ?? {})).toEqual([
      "dueDate",
    ]);

    schedule.onChange({ allDay: false });
    expect(onPatch).toHaveBeenLastCalledWith({ allDay: false });
    expect(Object.keys(onPatch.mock.calls.at(-1)?.[0] ?? {})).toEqual([
      "allDay",
    ]);

    schedule.onChange({ repeat: null });
    expect(onPatch).toHaveBeenLastCalledWith({ repeat: null });
    expect(Object.keys(onPatch.mock.calls.at(-1)?.[0] ?? {})).toEqual([
      "repeat",
    ]);

    schedule.onChange({ deadlineEnabled: false });
    expect(onPatch).toHaveBeenLastCalledWith({ deadlineEnabled: false });
    expect(Object.keys(onPatch.mock.calls.at(-1)?.[0] ?? {})).toEqual([
      "deadlineEnabled",
    ]);

    schedule.onApply({
      dueDate: "2026-11-09",
      dueTime: "11:00",
      allDay: false,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-09",
      deadlineTime: "11:00",
    });
    expect(onApply).toHaveBeenLastCalledWith({
      dueDate: "2026-11-09",
      dueTime: "11:00",
      allDay: false,
      repeat: null,
      deadlineEnabled: false,
      deadlineDate: "2026-11-09",
      deadlineTime: "11:00",
    });
  });

  it("maps reminders step props and callbacks to the draft patch", () => {
    const { onPatch, onApply, onAmountInputChange } = renderSheet(
      "reminders",
      createValues({
        remindersEnabled: false,
        beforeDueEnabled: false,
        beforeDueAmount: 7,
        beforeDueUnit: "days",
        scheduledEnabled: true,
        scheduledIntervalDays: 3,
        scheduledTime: "18:45",
      }),
      "7",
    );
    const reminders = capturedStep(captured.reminders);

    expect(reminders.value).toEqual({
      remindersEnabled: false,
      beforeDueEnabled: false,
      beforeDueAmount: 7,
      beforeDueUnit: "days",
      scheduledEnabled: true,
      scheduledIntervalDays: 3,
      scheduledTime: "18:45",
    });
    expect(reminders.amountInput).toBe("7");

    reminders.onChange({ beforeDueUnit: "minutes" });
    expect(onPatch).toHaveBeenLastCalledWith({ beforeDueUnit: "minutes" });

    reminders.onAmountInputChange("12");
    expect(onAmountInputChange).toHaveBeenLastCalledWith("12");

    const applied = { ...reminders.value, beforeDueAmount: 12 };

    reminders.onApply(applied);
    expect(onApply).toHaveBeenLastCalledWith(applied);
  });
});
