import type { ReactElement } from "react";

import { useInfiniteScroll } from "~/hooks/use-infinite-scroll";
import { cn } from "~/lib/cn";
import type { ProjectResponse } from "~/lib/projects/types";
import type { SearchTaskDayGroup } from "~/lib/tasks/search-day-groups";
import type { TaskResponse } from "~/lib/tasks/types";

import { SearchDayGroup } from "./search-day-group";
import { SearchEmptyCard } from "./search-empty-card";
import { SearchLoadMore } from "./search-load-more";
import { SearchTasksSkeleton } from "./search-tasks-skeleton";

export interface SearchResultsProps {
  today: string;
  groups: SearchTaskDayGroup[];
  projects: ProjectResponse[];
  timeZone: string;
  now: Date;
  pendingTaskKey: string | null;
  completionError: string | null;
  expandedDates: ReadonlySet<string>;
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  isFetchNextPageError: boolean;
  isPlaceholderData: boolean;
  canLoadMore: boolean;
  onLoadMore: () => void;
  onRetryNextPage: () => void;
  onToggleDay: (date: string) => void;
  onToggleTask: (task: TaskResponse, nextCompleted: boolean) => void;
  onOpenTask: (task: TaskResponse) => void;
}

export function SearchResults({
  today,
  groups,
  projects,
  timeZone,
  now,
  pendingTaskKey,
  completionError,
  expandedDates,
  hasNextPage,
  isFetchingNextPage,
  isFetchNextPageError,
  isPlaceholderData,
  canLoadMore,
  onLoadMore,
  onRetryNextPage,
  onToggleDay,
  onToggleTask,
  onOpenTask,
}: SearchResultsProps): ReactElement {
  const projectsById = new Map(
    projects.map((project) => [project.id, project]),
  );
  const sentinelRef = useInfiniteScroll({ enabled: canLoadMore, onLoadMore });
  const showPlaceholderSkeleton = isPlaceholderData && groups.length === 0;
  const showEmptyCard =
    groups.length === 0 &&
    !hasNextPage &&
    !isFetchingNextPage &&
    !isPlaceholderData;

  return (
    <section
      className={cn(
        "flex flex-1 flex-col gap-2",
        !showPlaceholderSkeleton && "pt-4",
      )}
    >
      {completionError ? (
        <p
          className="px-[15px] text-[13px] leading-[1.4] text-app-destructive"
          role="alert"
        >
          {completionError}
        </p>
      ) : null}
      {groups.length > 0 ? (
        <div className="flex flex-col gap-[15px]">
          {groups.map((group) => (
            <SearchDayGroup
              expanded={expandedDates.has(group.date)}
              group={group}
              key={group.date}
              now={now}
              onOpenTask={onOpenTask}
              onToggleExpanded={onToggleDay}
              onToggleTask={onToggleTask}
              pendingTaskKey={pendingTaskKey}
              projectsById={projectsById}
              timeZone={timeZone}
              today={today}
            />
          ))}
        </div>
      ) : null}
      {showPlaceholderSkeleton ? <SearchTasksSkeleton /> : null}
      {showEmptyCard ? <SearchEmptyCard /> : null}
      {hasNextPage ? (
        <div aria-hidden="true" className="h-px w-full" ref={sentinelRef} />
      ) : null}
      <SearchLoadMore
        hasNextPage={hasNextPage}
        isFetchNextPageError={isFetchNextPageError}
        isFetchingNextPage={isFetchingNextPage}
        onRetry={onRetryNextPage}
      />
    </section>
  );
}
