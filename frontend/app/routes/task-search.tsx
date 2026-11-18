import { useEffect, useReducer, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { SearchFiltersSheet } from "~/components/tasks/search/filters/search-filters-sheet";
import { QuickCalendar } from "~/components/tasks/search/quick-calendar";
import { SearchFilterBar } from "~/components/tasks/search/search-filter-bar";
import { SearchResults } from "~/components/tasks/search/search-results";
import { SearchTasksError } from "~/components/tasks/search/search-tasks-error";
import { SearchTasksSkeleton } from "~/components/tasks/search/search-tasks-skeleton";
import { TaskSegments } from "~/components/tasks/task-segments";
import { AddTaskButton } from "~/components/tasks/today/add-task-button";
import { SearchField } from "~/components/ui/search-field";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import {
  useSearchTasksData,
  useToggleSearchTaskCompletion,
} from "~/hooks/use-search-tasks";
import { useTaskSegmentNavigation } from "~/hooks/use-task-segment-navigation";
import { labelsQueryOptions } from "~/lib/labels/labels-query";
import { CONTENT_BOTTOM_PADDING_WITH_FAB } from "~/lib/layout";
import { projectsQueryOptions } from "~/lib/projects/projects-query";
import {
  getCompletionError,
  getPendingTaskKey,
} from "~/lib/tasks/completion-feedback";
import { formatZonedToday } from "~/lib/tasks/date-time";
import { resolveQuickCalendarDate } from "~/lib/tasks/quick-calendar";
import { groupSearchTasksByDate } from "~/lib/tasks/search-day-groups";
import type { FiltersStep } from "~/lib/tasks/search-filters";
import {
  countActiveFilterGroups,
  filterTasksForDisplay,
  pruneMissingIds,
} from "~/lib/tasks/search-filters";
import {
  createSearchFiltersState,
  searchFiltersReducer,
} from "~/lib/tasks/search-filters-reducer";
import { shouldLoadNextPage } from "~/lib/tasks/search-pagination";
import { flattenSearchTasks } from "~/lib/tasks/search-tasks-cache";
import { shouldBlockTaskReactivation } from "~/lib/tasks/task-reactivation";
import { getTaskTarget, taskPath } from "~/lib/tasks/task-target";
import { showTaskPastDueToast } from "~/lib/tasks/task-toasts";
import type { TaskResponse } from "~/lib/tasks/types";
import { useAuth } from "~/providers/auth-provider";
import { useTelegram } from "~/providers/telegram-provider";
import type { Route } from "./+types/task-search";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Поиск задач — Milly" },
    { name: "description", content: "Поиск задач в Milly" },
  ];
}

export function loader({ request }: Route.LoaderArgs) {
  const state = new URL(request.url).searchParams.get("state");

  return { activeFilterPreview: import.meta.env.DEV && state === "filter" };
}

export default function TaskSearch({ loaderData }: Route.ComponentProps) {
  const { user } = useAuth();
  const timeZone = user?.timezone ?? "UTC";
  const now = new Date();
  const today = formatZonedToday(now, timeZone);
  const [inputValue, setInputValue] = useState("");
  const [isSearchFocused, setIsSearchFocused] = useState(false);
  const query = inputValue.trim();
  const { haptics } = useTelegram();
  const navigate = useNavigate();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();
  const [filtersState, dispatchFilters] = useReducer(
    searchFiltersReducer,
    undefined,
    createSearchFiltersState,
  );
  const appliedFilters = filtersState.applied;
  const [expandedDates, setExpandedDates] = useState<ReadonlySet<string>>(
    () => new Set(),
  );

  const searchQuery = useSearchTasksData(timeZone, query, appliedFilters);
  const projectsQuery = useQuery(projectsQueryOptions);
  const labelsQuery = useQuery(labelsQueryOptions);
  const toggleMutation = useToggleSearchTaskCompletion(
    timeZone,
    query,
    appliedFilters,
  );

  useEffect(() => {
    const projects = projectsQuery.data;

    if (!projects) return;

    const projectIds = pruneMissingIds(
      appliedFilters.projectIds,
      projects.map((project) => project.id),
    );

    if (projectIds.join(",") !== appliedFilters.projectIds.join(",")) {
      dispatchFilters({ type: "patchAll", patch: { projectIds } });
    }
  }, [projectsQuery.data, appliedFilters.projectIds]);

  useEffect(() => {
    const labels = labelsQuery.data;

    if (!labels) return;

    const labelIds = pruneMissingIds(
      appliedFilters.labelIds,
      labels.map((label) => label.id),
    );

    if (labelIds.join(",") !== appliedFilters.labelIds.join(",")) {
      dispatchFilters({ type: "patchAll", patch: { labelIds } });
    }
  }, [labelsQuery.data, appliedFilters.labelIds]);

  const displayedTasks = filterTasksForDisplay(
    flattenSearchTasks(searchQuery.data),
    appliedFilters,
  );
  const groups = groupSearchTasksByDate(displayedTasks);
  const canLoadMore = shouldLoadNextPage({
    hasNextPage: searchQuery.hasNextPage,
    isFetchingNextPage: searchQuery.isFetchingNextPage,
    isFetchNextPageError: searchQuery.isFetchNextPageError,
    isPlaceholderData: searchQuery.isPlaceholderData,
  });
  const pendingTaskKey = getPendingTaskKey(toggleMutation);
  const completionError = getCompletionError(toggleMutation);
  const previewActive = loaderData.activeFilterPreview;
  const activeFilterCount = previewActive
    ? 1
    : countActiveFilterGroups(appliedFilters);
  const activeProject = previewActive || appliedFilters.projectIds.length > 0;
  const activeLabels = appliedFilters.labelIds.length > 0;
  const activePriority = appliedFilters.priorities.length > 0;
  const activeStatus = appliedFilters.status !== "all";
  const activeRecurrence = appliedFilters.recurrence !== "all";

  function handleToggleTask(task: TaskResponse, nextCompleted: boolean) {
    if (shouldBlockTaskReactivation(task, nextCompleted, new Date())) {
      toggleMutation.reset();
      showTaskPastDueToast();
      return;
    }

    const target = getTaskTarget(task);

    if (target === null) return;
    if (!nextCompleted && task.id === null) return;

    toggleMutation.mutate({ target, nextCompleted });
  }

  function handleAddTask() {
    haptics.selection();
    void navigate("/");
  }

  function handleOpenTask(task: TaskResponse) {
    haptics.selection();
    void navigate(taskPath(task));
  }

  function handleToggleDay(date: string) {
    haptics.selection();
    setExpandedDates((current) => {
      const next = new Set(current);

      if (next.has(date)) {
        next.delete(date);
      } else {
        next.add(date);
      }

      return next;
    });
  }

  function handleLoadMore() {
    if (canLoadMore) {
      void searchQuery.fetchNextPage();
    }
  }

  function handleRetryNextPage() {
    void searchQuery.fetchNextPage();
  }

  function handleSelectDate(date: string) {
    haptics.selection();
    dispatchFilters({
      type: "patchAll",
      patch: { date: resolveQuickCalendarDate(appliedFilters.date, date) },
    });
  }

  function openFilters(step: FiltersStep) {
    haptics.selection();
    dispatchFilters({ type: "open", step });
  }

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        style={{
          paddingBottom: CONTENT_BOTTOM_PADDING_WITH_FAB,
        }}
      >
        <div className="pb-[15px] pt-[15px]">
          <TaskSegments value="search" onSelect={onSelectSegment} />
        </div>
        <SearchField
          ariaLabel="Поиск задач"
          value={inputValue}
          onChange={setInputValue}
          onBlur={() => setIsSearchFocused(false)}
          onFocus={() => setIsSearchFocused(true)}
          variant="stroke"
        />
        <SearchFilterBar
          activeFilterCount={activeFilterCount}
          activeLabels={activeLabels}
          activePriority={activePriority}
          activeProject={activeProject}
          activeRecurrence={activeRecurrence}
          activeStatus={activeStatus}
          onOpenAll={() => openFilters("all")}
          onOpenLabels={() => openFilters("labels")}
          onOpenPriority={() => openFilters("priority")}
          onOpenProject={() => openFilters("project")}
          onOpenRecurrence={() => openFilters("recurrence")}
          onOpenStatus={() => openFilters("status")}
        />
        <QuickCalendar
          onOpenCalendar={() => openFilters("date")}
          onSelectDate={handleSelectDate}
          selectedDate={appliedFilters.date}
          today={today}
        />
        {searchQuery.data === undefined && searchQuery.isPending ? (
          <SearchTasksSkeleton />
        ) : searchQuery.data === undefined && searchQuery.isError ? (
          <SearchTasksError onRetry={() => void searchQuery.refetch()} />
        ) : (
          <SearchResults
            groups={groups}
            expandedDates={expandedDates}
            hasNextPage={searchQuery.hasNextPage}
            isFetchingNextPage={searchQuery.isFetchingNextPage}
            isFetchNextPageError={searchQuery.isFetchNextPageError}
            isPlaceholderData={searchQuery.isPlaceholderData}
            canLoadMore={canLoadMore}
            onLoadMore={handleLoadMore}
            onRetryNextPage={handleRetryNextPage}
            onToggleDay={handleToggleDay}
            projects={projectsQuery.data ?? []}
            timeZone={timeZone}
            now={now}
            pendingTaskKey={pendingTaskKey}
            completionError={completionError}
            onToggleTask={handleToggleTask}
            onOpenTask={handleOpenTask}
          />
        )}
      </div>

      <SearchFiltersSheet
        state={filtersState}
        today={today}
        labels={labelsQuery.data ?? []}
        isLabelsLoading={labelsQuery.isPending}
        isLabelsError={labelsQuery.isError}
        onRetryLabels={() => void labelsQuery.refetch()}
        projects={projectsQuery.data ?? []}
        isProjectsLoading={projectsQuery.isPending}
        isProjectsError={projectsQuery.isError}
        onRetryProjects={() => void projectsQuery.refetch()}
        onOpenStep={(step) => openFilters(step)}
        onBack={() => dispatchFilters({ type: "back" })}
        onClose={() => dispatchFilters({ type: "close" })}
        onApplyStep={(patch) => dispatchFilters({ type: "applyStep", patch })}
        onApplyAll={() => dispatchFilters({ type: "applyAll" })}
        onReset={() => dispatchFilters({ type: "reset" })}
      />

      <AddTaskButton hidden={isSearchFocused} onClick={handleAddTask} />
      <BottomNavigationDock
        active="tasks"
        hidden={isSearchFocused}
        onSelect={onSelectTab}
      />
    </main>
  );
}
