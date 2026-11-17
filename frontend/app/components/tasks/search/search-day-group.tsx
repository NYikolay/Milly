import type { ReactElement } from "react";

import { TaskListSection } from "~/components/tasks/task-list-section";
import type { ProjectResponse } from "~/lib/projects/types";
import { formatSearchDayLabel } from "~/lib/tasks/date-time";
import type { SearchTaskDayGroup } from "~/lib/tasks/search-day-groups";
import { SEARCH_DAY_PREVIEW_LIMIT } from "~/lib/tasks/search-day-groups";
import type { TaskResponse } from "~/lib/tasks/types";

export interface SearchDayGroupProps {
  group: SearchTaskDayGroup;
  today: string;
  projectsById: ReadonlyMap<number, ProjectResponse>;
  timeZone: string;
  now: Date;
  pendingTaskKey: string | null;
  expanded: boolean;
  onToggleExpanded: (date: string) => void;
  onToggleTask: (task: TaskResponse, nextCompleted: boolean) => void;
  onOpenTask: (task: TaskResponse) => void;
}

export function SearchDayGroup({
  group,
  today,
  projectsById,
  timeZone,
  now,
  pendingTaskKey,
  expanded,
  onToggleExpanded,
  onToggleTask,
  onOpenTask,
}: SearchDayGroupProps): ReactElement {
  return (
    <TaskListSection
      expanded={expanded}
      id={`search-day-${group.date}`}
      now={now}
      onOpenTask={onOpenTask}
      onToggleExpanded={() => onToggleExpanded(group.date)}
      onToggleTask={onToggleTask}
      pendingTaskKey={pendingTaskKey}
      previewLimit={SEARCH_DAY_PREVIEW_LIMIT}
      projectsById={projectsById}
      tasks={group.tasks}
      timeZone={timeZone}
      title={formatSearchDayLabel(group.date, today)}
    />
  );
}
