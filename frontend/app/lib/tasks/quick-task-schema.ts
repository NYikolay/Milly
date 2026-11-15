import type { FieldErrors, Resolver } from "react-hook-form";
import { z } from "zod";

import { getDefaultDue, isValidTime } from "./date-time";
import type { Priority, TaskRepeat } from "./types";

export type DueUnit = "minutes" | "hours" | "days";

export interface QuickTaskDraft {
  title: string;
  dueDate: string;
  dueTime: string;
  allDay: boolean;
  repeat: TaskRepeat | null;
  deadlineEnabled: boolean;
  deadlineDate: string;
  deadlineTime: string;
  priority: Priority;
  projectId: number | null;
  labelIds: number[];
  remindersEnabled: boolean;
  beforeDueEnabled: boolean;
  beforeDueAmount: number;
  beforeDueUnit: DueUnit;
  scheduledEnabled: boolean;
  scheduledIntervalDays: number;
  scheduledTime: string;
}

const MIN_API_DATE = "2025-01-01";
const MAX_API_DATE = "2100-12-31";
const MAX_LABEL_COUNT = 100;
const MIN_REPEAT_VALUE = 1;
const MAX_REPEAT_VALUE = 99;

const API_DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const TIME_PATTERN = /^([01]\d|2[0-3]):[0-5]\d$/;

const dueDateSchema = z
  .string()
  .regex(API_DATE_PATTERN)
  .refine((date) => date >= MIN_API_DATE && date <= MAX_API_DATE);

const timeSchema = z.string().regex(TIME_PATTERN);

const prioritySchema = z.enum([
  "urgent_important",
  "important_not_urgent",
  "urgent_not_important",
  "neither",
]);

const scheduledIntervalSchema = z.union([
  z.literal(1),
  z.literal(2),
  z.literal(3),
  z.literal(4),
  z.literal(7),
]);

const repeatValueSchema = z
  .number()
  .int()
  .min(MIN_REPEAT_VALUE)
  .max(MAX_REPEAT_VALUE);

const repeatSchema: z.ZodType<TaskRepeat> = z.object({
  period: z.enum(["day", "week", "month", "year"]),
  interval: repeatValueSchema,
  end: z.discriminatedUnion("type", [
    z.object({ type: z.literal("never") }),
    z.object({
      type: z.literal("after_count"),
      count: repeatValueSchema,
    }),
    z.object({ type: z.literal("until"), date: dueDateSchema }),
  ]),
});

export const quickTaskSchema: z.ZodType<QuickTaskDraft> = z
  .object({
    title: z.string().trim().min(1).max(120),
    dueDate: dueDateSchema,
    dueTime: z.string(),
    allDay: z.boolean(),
    repeat: repeatSchema.nullable(),
    deadlineEnabled: z.boolean(),
    deadlineDate: dueDateSchema,
    deadlineTime: z.string(),
    priority: prioritySchema,
    projectId: z.number().int().positive().nullable(),
    labelIds: z
      .array(z.number().int().positive())
      .max(MAX_LABEL_COUNT)
      .refine((labelIds) => new Set(labelIds).size === labelIds.length),
    remindersEnabled: z.boolean(),
    beforeDueEnabled: z.boolean(),
    beforeDueAmount: z.number().int().min(1),
    beforeDueUnit: z.enum(["minutes", "hours", "days"]),
    scheduledEnabled: z.boolean(),
    scheduledIntervalDays: scheduledIntervalSchema,
    scheduledTime: timeSchema,
  })
  .superRefine((draft, ctx) => {
    if (!draft.allDay && !isValidTime(draft.dueTime)) {
      ctx.addIssue({
        code: "custom",
        path: ["dueTime"],
        message: "Укажите время",
      });
    }

    if (
      draft.repeat !== null &&
      draft.repeat.end.type === "until" &&
      draft.repeat.end.date < draft.dueDate
    ) {
      ctx.addIssue({
        code: "custom",
        path: ["repeat"],
        message: "Дата окончания не может быть раньше даты задачи",
      });
    }

    if (!draft.deadlineEnabled || draft.repeat !== null) {
      return;
    }

    if (draft.allDay) {
      if (draft.deadlineDate < draft.dueDate) {
        ctx.addIssue({
          code: "custom",
          path: ["deadlineDate"],
          message: "Дедлайн не может быть раньше срока задачи.",
        });
      }

      return;
    }

    if (!isValidTime(draft.deadlineTime)) {
      ctx.addIssue({
        code: "custom",
        path: ["deadlineTime"],
        message: "Укажите время",
      });
    }

    if (
      isValidTime(draft.dueTime) &&
      isValidTime(draft.deadlineTime) &&
      `${draft.deadlineDate}T${draft.deadlineTime}` <
        `${draft.dueDate}T${draft.dueTime}`
    ) {
      ctx.addIssue({
        code: "custom",
        path: ["deadlineDate"],
        message: "Дедлайн не может быть раньше срока задачи.",
      });
    }
  });

const QUICK_TASK_FIELD_KEYS = [
  "title",
  "dueDate",
  "dueTime",
  "allDay",
  "repeat",
  "deadlineEnabled",
  "deadlineDate",
  "deadlineTime",
  "priority",
  "projectId",
  "labelIds",
  "remindersEnabled",
  "beforeDueEnabled",
  "beforeDueAmount",
  "beforeDueUnit",
  "scheduledEnabled",
  "scheduledIntervalDays",
  "scheduledTime",
] as const satisfies readonly (keyof QuickTaskDraft)[];

const QUICK_TASK_FIELDS = new Set<string>(QUICK_TASK_FIELD_KEYS);

export const quickTaskResolver: Resolver<QuickTaskDraft> = async (values) => {
  const result = quickTaskSchema.safeParse(values);

  if (result.success) {
    return { values: result.data, errors: {} };
  }

  const errors: FieldErrors<QuickTaskDraft> = {};

  for (const issue of result.error.issues) {
    const field = issue.path[0];

    if (typeof field !== "string" || !QUICK_TASK_FIELDS.has(field)) {
      continue;
    }

    const key = field as keyof QuickTaskDraft;

    if (errors[key]) {
      continue;
    }

    errors[key] = { type: issue.code, message: issue.message };
  }

  return { values: {}, errors };
};

export function createQuickTaskDefaults(
  now: Date,
  timeZone: string,
): QuickTaskDraft {
  const due = getDefaultDue(now, timeZone);

  return {
    title: "",
    dueDate: due.date,
    dueTime: due.time,
    allDay: false,
    repeat: null,
    deadlineEnabled: false,
    deadlineDate: due.date,
    deadlineTime: due.time,
    priority: "important_not_urgent",
    projectId: null,
    labelIds: [],
    remindersEnabled: true,
    beforeDueEnabled: true,
    beforeDueAmount: 1,
    beforeDueUnit: "hours",
    scheduledEnabled: false,
    scheduledIntervalDays: 1,
    scheduledTime: "14:00",
  };
}

export function isQuickTaskSubmittable(
  draft: Pick<QuickTaskDraft, "title">,
  isPending: boolean,
): boolean {
  return !isPending && draft.title.trim().length > 0;
}
