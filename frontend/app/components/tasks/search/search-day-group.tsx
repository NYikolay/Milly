import type { ReactElement } from "react";

import { TodayTaskRow } from "~/components/tasks/today/today-task-row";
import type { ProjectResponse } from "~/lib/projects/types";
import { formatSearchDayLabel } from "~/lib/tasks/date-time";
import type { SearchTaskDayGroup } from "~/lib/tasks/search-day-groups";
import { SEARCH_DAY_PREVIEW_LIMIT } from "~/lib/tasks/search-day-groups";
import { taskKey } from "~/lib/tasks/task-target";
import { getVisibleTasks } from "~/lib/tasks/today-tasks";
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
  const headingId = `search-day-${group.date}-title`;
  const listId = `search-day-${group.date}-list`;
  const hasOverflow = group.tasks.length > SEARCH_DAY_PREVIEW_LIMIT;

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <h2
        className="px-[15px] text-[15px] font-semibold leading-[18px] text-app-text-secondary"
        id={headingId}
      >
        {formatSearchDayLabel(group.date, today)}
      </h2>
      <ul
        className="flex flex-col rounded-[20px] bg-app-card px-[15px] py-[15px]"
        id={listId}
      >
        {getVisibleTasks(
          group.tasks,
          SEARCH_DAY_PREVIEW_LIMIT,
          expanded,
        ).map((task, index, visible) => {
          const key = taskKey(task);

          return (
            <TodayTaskRow
              isLast={index === visible.length - 1}
              isPending={pendingTaskKey === key}
              key={key}
              now={now}
              onOpen={onOpenTask}
              onToggle={onToggleTask}
              project={
                task.project_id === null
                  ? undefined
                  : projectsById.get(task.project_id)
              }
              task={task}
              timeZone={timeZone}
            />
          );
        })}
      </ul>
      {hasOverflow ? (
        <button
          aria-controls={listId}
          aria-expanded={expanded}
          className="self-end px-[15px] text-[13px] leading-[1.4] text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
          onClick={() => onToggleExpanded(group.date)}
          type="button"
        >
          {expanded ? "Свернуть" : `Посмотреть все (${group.tasks.length})`}
        </button>
      ) : null}
    </section>
  );
}
