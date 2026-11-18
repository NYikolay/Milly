import type { ReactElement } from "react";

import { TodayTaskRow } from "~/components/tasks/today/today-task-row";
import { Collapsible } from "~/components/ui/collapsible";
import { cn } from "~/lib/cn";
import type { ProjectResponse } from "~/lib/projects/types";
import { taskKey } from "~/lib/tasks/task-target";
import type { TaskResponse } from "~/lib/tasks/types";

export interface TaskListSectionProps {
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

export function TaskListSection({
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
}: TaskListSectionProps): ReactElement {
  const headingId = `${id}-title`;
  const listId = `${id}-list`;
  const hasOverflow = tasks.length > previewLimit;
  const previewTasks = tasks.slice(0, previewLimit);
  const extraTasks = hasOverflow ? tasks.slice(previewLimit) : [];

  const renderRow = (task: TaskResponse, isLast: boolean) => {
    const key = taskKey(task);

    return (
      <TodayTaskRow
        isLast={isLast}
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
  };

  return (
    <section
      aria-labelledby={headingId}
      className={cn("flex flex-col gap-2", className)}
    >
      <div className="flex items-center justify-between gap-[5px] px-[15px]">
        <h2
          className="text-[16px] font-semibold leading-[19px] text-app-text-secondary"
          id={headingId}
        >
          {title}
        </h2>
        {hasOverflow && !expanded ? (
          <button
            aria-controls={listId}
            aria-expanded={expanded}
            className="text-[13px] leading-[1.4] text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
            onClick={onToggleExpanded}
            type="button"
          >
            Посмотреть все ({tasks.length})
          </button>
        ) : null}
      </div>
      <div
        className="flex flex-col rounded-[28px] bg-app-card px-[15px] py-[5px]"
        id={listId}
      >
        <ul className="flex flex-col">
          {previewTasks.map((task, index) =>
            renderRow(
              task,
              index === previewTasks.length - 1 && (!hasOverflow || !expanded),
            ),
          )}
        </ul>
        {hasOverflow ? (
          <Collapsible open={expanded}>
            <ul className="flex flex-col">
              {extraTasks.map((task, index) =>
                renderRow(task, index === extraTasks.length - 1),
              )}
            </ul>
            <div className="flex justify-center pb-[15px]">
              <button
                aria-controls={listId}
                aria-expanded="true"
                className="text-[13px] leading-[1.4] text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
                onClick={onToggleExpanded}
                type="button"
              >
                Свернуть
              </button>
            </div>
          </Collapsible>
        ) : null}
      </div>
    </section>
  );
}
