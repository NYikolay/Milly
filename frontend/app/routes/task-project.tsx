import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { TaskDetailError } from "~/components/tasks/detail/task-detail-error";
import { TaskProjectSkeleton } from "~/components/tasks/project/task-project-skeleton";
import { TaskProjectView } from "~/components/tasks/project/task-project-view";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import { useTaskDetail } from "~/hooks/use-task-detail";
import { useTelegramBackButton } from "~/hooks/use-telegram-back-button";
import { useTextEntryFocus } from "~/hooks/use-text-entry-focus";
import { useUpdateTaskProject } from "~/hooks/use-update-task-project";
import { ApiError } from "~/lib/api/errors";
import { shouldGoBack } from "~/lib/errors/navigation";
import { CONTENT_BOTTOM_PADDING } from "~/lib/layout";
import { projectsQueryOptions } from "~/lib/projects/projects-query";
import {
  parseTaskIdTarget,
  taskTargetPath,
  type TaskTarget,
} from "~/lib/tasks/task-target";
import type { TaskEditScope } from "~/lib/tasks/types";
import { useTelegram } from "~/providers/telegram-provider";
import type { Route } from "./+types/task-project";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Проект — Milly" },
    { name: "description", content: "Изменение проекта задачи в Milly" },
  ];
}

export interface TaskProjectScreenProps {
  target: TaskTarget | null;
}

function resolveHookTarget(target: TaskTarget | null): TaskTarget | number {
  if (target === null) return 0;

  return target.kind === "task" ? target.taskId : target;
}

export function TaskProjectScreen({
  target,
}: TaskProjectScreenProps): ReactNode {
  const { haptics } = useTelegram();
  const navigate = useNavigate();
  const onSelectTab = useBottomNavigation();
  const textEntryFocus = useTextEntryFocus();
  const hookTarget = resolveHookTarget(target);

  const taskQuery = useTaskDetail(hookTarget, target !== null);
  const projectsQuery = useQuery({
    ...projectsQueryOptions,
    enabled: target !== null,
  });
  const isSeries = taskQuery.data?.series_id != null;
  const scope: TaskEditScope | undefined = isSeries ? "all" : undefined;
  const mutation = useUpdateTaskProject(hookTarget, scope);
  useTelegramBackButton(handleBack);

  function handleBack() {
    haptics.selection();
    if (shouldGoBack(window.history.state)) {
      void navigate(-1);
      return;
    }
    void navigate(target === null ? "/tasks" : taskTargetPath(target));
  }

  function handleSelect(projectId: number | null) {
    if (taskQuery.data && projectId !== taskQuery.data.project_id) {
      mutation.mutate(projectId);
    }
    handleBack();
  }

  let content: ReactNode;

  if (target === null) {
    content = (
      <TaskDetailError
        kind="not-found"
        onBack={handleBack}
        onRetry={handleBack}
      />
    );
  } else if (taskQuery.isPending) {
    content = <TaskProjectSkeleton />;
  } else if (!taskQuery.data) {
    const isNotFound =
      taskQuery.error instanceof ApiError && taskQuery.error.status === 404;
    content = (
      <TaskDetailError
        kind={isNotFound ? "not-found" : "load-error"}
        onBack={handleBack}
        onRetry={() => void taskQuery.refetch()}
      />
    );
  } else {
    content = (
      <div className="flex flex-col gap-2">
        <TaskProjectView
          isProjectsError={projectsQuery.isError}
          isProjectsLoading={projectsQuery.isPending}
          onRetryProjects={() => void projectsQuery.refetch()}
          onSelect={handleSelect}
          projects={projectsQuery.data ?? []}
          selectedProjectId={taskQuery.data.project_id}
        />
        {isSeries ? (
          <p className="px-[15px] text-[13px] leading-[1.4] text-app-text-secondary">
            Проект будет изменён для всех регулярных задач серии.
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        onBlur={textEntryFocus.onBlur}
        onFocus={textEntryFocus.onFocus}
        style={{
          paddingBottom: CONTENT_BOTTOM_PADDING,
        }}
      >
        {content}
      </div>
      <BottomNavigationDock
        active="tasks"
        hidden={textEntryFocus.isTextEntryFocused}
        onSelect={onSelectTab}
      />
    </main>
  );
}

export default function TaskProject() {
  const { id } = useParams<{ id: string }>();

  return <TaskProjectScreen target={parseTaskIdTarget(id)} />;
}
