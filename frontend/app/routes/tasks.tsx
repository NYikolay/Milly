import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { QuickAddComposer } from "~/components/tasks/quick-add/quick-add-composer";
import { AddTaskButton } from "~/components/tasks/today/add-task-button";
import { TodayTasksError } from "~/components/tasks/today/today-tasks-error";
import { TodayTasksSkeleton } from "~/components/tasks/today/today-tasks-skeleton";
import { TodayTasksView } from "~/components/tasks/today/today-tasks-view";
import { VoiceRecorderSheet } from "~/components/voice/voice-recorder-sheet";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import { useTaskSegmentNavigation } from "~/hooks/use-task-segment-navigation";
import {
  useTodayTasksData,
  useToggleTaskCompletion,
} from "~/hooks/use-today-tasks";
import {
  getCompletionError,
  getPendingTaskKey,
} from "~/lib/tasks/completion-feedback";
import { formatZonedToday, formatZonedTodayLabel } from "~/lib/tasks/date-time";
import { CONTENT_BOTTOM_PADDING_WITH_FAB } from "~/lib/layout";
import { projectsQueryOptions } from "~/lib/projects/projects-query";
import { shouldBlockTaskReactivation } from "~/lib/tasks/task-reactivation";
import { getTaskTarget, taskPath } from "~/lib/tasks/task-target";
import { showTaskPastDueToast } from "~/lib/tasks/task-toasts";
import type { TaskResponse } from "~/lib/tasks/types";
import { useAuth } from "~/providers/auth-provider";
import { useTelegram } from "~/providers/telegram-provider";
import type { Route } from "./+types/tasks";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Задачи — Milly" },
    { name: "description", content: "Задачи на сегодня в Milly" },
  ];
}

export default function Tasks() {
  const { user } = useAuth();
  const timeZone = user?.timezone ?? "UTC";
  const now = new Date();
  const today = formatZonedToday(now, timeZone);
  const dateLabel = formatZonedTodayLabel(now, timeZone);
  const { haptics } = useTelegram();
  const navigate = useNavigate();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();

  const [expanded, setExpanded] = useState({
    planned: false,
    completed: false,
  });
  const [activeModal, setActiveModal] = useState<"voice" | null>(null);

  const overviewQuery = useTodayTasksData(timeZone, today);
  const projectsQuery = useQuery(projectsQueryOptions);
  const toggleMutation = useToggleTaskCompletion(timeZone, today);

  const pendingTaskKey = getPendingTaskKey(toggleMutation);
  const completionError = getCompletionError(toggleMutation);
  const overview = overviewQuery.data;

  function handleToggleTask(
    task: TaskResponse,
    nextCompleted: boolean,
  ) {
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

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        style={{
          paddingBottom: CONTENT_BOTTOM_PADDING_WITH_FAB,
        }}
      >
        {overviewQuery.isPending ? (
          <TodayTasksSkeleton />
        ) : overview === undefined ? (
          <TodayTasksError
            dateLabel={dateLabel}
            onRetry={() => void overviewQuery.refetch()}
            onSelectSegment={onSelectSegment}
          />
        ) : (
          <TodayTasksView
            completionError={completionError}
            emptyContent={
              <QuickAddComposer
                onVoice={() => {
                  haptics.impact("light");
                  setActiveModal("voice");
                }}
              />
            }
            expanded={expanded}
            now={now}
            onToggleExpanded={(group) => {
              haptics.selection();
              setExpanded((current) => ({
                ...current,
                [group]: !current[group],
              }));
            }}
            onToggleTask={handleToggleTask}
            onOpenTask={handleOpenTask}
            onSelectSegment={onSelectSegment}
            pendingTaskKey={pendingTaskKey}
            progress={overview.progress}
            projects={projectsQuery.data ?? []}
            tasks={overview.tasks}
            timeZone={timeZone}
          />
        )}
      </div>

      <AddTaskButton onClick={handleAddTask} />
      <BottomNavigationDock active="tasks" onSelect={onSelectTab} />
      <VoiceRecorderSheet
        open={activeModal === "voice"}
        onOpenChange={(open) => setActiveModal(open ? "voice" : null)}
      />
    </main>
  );
}
