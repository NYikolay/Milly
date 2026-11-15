export type Priority =
  | "urgent_important"
  | "important_not_urgent"
  | "urgent_not_important"
  | "neither";

export type RepeatPeriod = "day" | "week" | "month" | "year";

export type RepeatEnd =
  | { type: "never" }
  | { type: "after_count"; count: number }
  | { type: "until"; date: string };

export interface TaskRepeat {
  period: RepeatPeriod;
  interval: number;
  end: RepeatEnd;
}

export type TaskEditScope = "this" | "all";

export type TaskDeleteScope = "this" | "this_and_following" | "all";

export interface LabelRef {
  id: number;
  name: string;
}

export type ReminderKind = "before_due" | "scheduled";

export interface ReminderInput {
  kind: ReminderKind;
  enabled?: boolean;
  offset_minutes?: number | null;
  interval_days?: number | null;
  time_of_day?: string | null;
}

export interface TaskCreateInput {
  title: string;
  description?: string | null;
  priority?: Priority;
  due_date: string;
  due_time?: string | null;
  all_day?: boolean;
  timezone?: string | null;
  deadline_at?: string | null;
  project_id?: number | null;
  label_ids?: number[];
  reminders_enabled?: boolean;
  reminders?: ReminderInput[];
  repeat?: TaskRepeat | null;
}

export interface TaskUpdateInput {
  title?: string;
  description?: string | null;
  priority?: Priority;
  due_date?: string;
  due_time?: string | null;
  all_day?: boolean;
  timezone?: string | null;
  deadline_at?: string | null;
  repeat?: TaskRepeat | null;
  reminders_enabled?: boolean;
  reminders?: ReminderInput[];
  project_id?: number | null;
  label_ids?: number[];
}

export interface ReminderResponse {
  id: number;
  kind: ReminderKind;
  enabled: boolean;
  offset_minutes: number | null;
  interval_days: number | null;
  time_of_day: string | null;
  timezone: string | null;
  next_run_at: string | null;
}

export interface TaskResponse {
  id: number | null;
  series_id: number | null;
  project_id: number | null;
  title: string;
  description: string | null;
  priority: Priority;
  due_date: string;
  due_time: string | null;
  all_day: boolean;
  timezone: string;
  due_at: string;
  deadline_at: string | null;
  repeat: TaskRepeat | null;
  occurrence_on: string | null;
  is_virtual: boolean;
  is_exception: boolean;
  recurrence_locked: boolean;
  completed_at: string | null;
  reminders_enabled: boolean;
  labels: LabelRef[];
  reminders: ReminderResponse[];
  created_at: string;
  updated_at: string;
}

export type TaskListStatus = "all" | "open" | "completed" | "overdue";

export type TaskListRecurrence = "all" | "recurring" | "one_off";

export interface TaskListQuery {
  date?: string;
  project_ids?: number[];
  priorities?: Priority[];
  status?: TaskListStatus;
  recurrence?: TaskListRecurrence;
  repeat_period?: RepeatPeriod;
  limit?: number;
  cursor?: string;
  q?: string;
}

export interface TaskListResponse {
  items: TaskResponse[];
  next_cursor: string | null;
}

export interface TodayProgressResponse {
  total: number;
  completed: number;
  remaining: number;
}
