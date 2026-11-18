import type { ReactElement } from "react";

import { TaskListSection } from "~/components/tasks/task-list-section";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TaskResponse } from "~/lib/tasks/types";

export interface TodayTaskGroupProps {
  id: string;
  title: string;
  tasks: TaskResponse[];
  previewLimit: number;
  expanded: boolean;
  onToggleExpanded: () => void;
  projectsById: ReadonlyMap<number, ProjectResponse>;
  timeZone: string;
  now: Date;
  pendingTaskKey: string | null;
  onToggleTask: (task: TaskResponse, nextCompleted: boolean) => void;
  onOpenTask: (task: TaskResponse) => void;
  className?: string;
}

export function TodayTaskGroup({
  id,
  title,
  tasks,
  previewLimit,
  expanded,
  onToggleExpanded,
  projectsById,
  timeZone,
  now,
  pendingTaskKey,
  onToggleTask,
  onOpenTask,
  className,
}: TodayTaskGroupProps): ReactElement {
  return (
    <TaskListSection
      className={className}
      expanded={expanded}
      id={id}
      now={now}
      onOpenTask={onOpenTask}
      onToggleExpanded={onToggleExpanded}
      onToggleTask={onToggleTask}
      pendingTaskKey={pendingTaskKey}
      previewLimit={previewLimit}
      projectsById={projectsById}
      tasks={tasks}
      timeZone={timeZone}
      title={title}
    />
  );
}
