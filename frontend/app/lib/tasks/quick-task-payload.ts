import type { QuickTaskDraft } from "./quick-task-schema";
import { buildReminderRules } from "./reminders";
import { buildScheduleCreateFields } from "./schedule";
import type { ReminderInput, TaskCreateInput } from "./types";

function dedupeLabelIds(labelIds: number[]): number[] {
  return [...new Set(labelIds)];
}

export function buildReminderInputs(draft: QuickTaskDraft): {
  enabled: boolean;
  reminders: ReminderInput[];
} {
  if (!draft.remindersEnabled) {
    return { enabled: false, reminders: [] };
  }

  const reminders = buildReminderRules(draft);

  if (reminders.length === 0) {
    return { enabled: false, reminders: [] };
  }

  return { enabled: true, reminders };
}

export function toTaskCreateInput(
  draft: QuickTaskDraft,
  timeZone: string,
): TaskCreateInput {
  const { enabled, reminders } = buildReminderInputs(draft);

  return {
    title: draft.title.trim(),
    ...buildScheduleCreateFields(
      {
        dueDate: draft.dueDate,
        dueTime: draft.dueTime,
        allDay: draft.allDay,
        repeat: draft.repeat,
        deadlineEnabled: draft.deadlineEnabled,
        deadlineDate: draft.deadlineDate,
        deadlineTime: draft.deadlineTime,
      },
      timeZone,
    ),
    priority: draft.priority,
    project_id: draft.projectId,
    label_ids: dedupeLabelIds(draft.labelIds),
    reminders_enabled: enabled,
    reminders,
  };
}
