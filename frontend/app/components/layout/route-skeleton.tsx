import type { ReactElement } from "react";
import { useLocation } from "react-router";

import { HomeSkeleton } from "~/components/home/home-skeleton";
import { TaskDetailSkeleton } from "~/components/tasks/detail/task-detail-skeleton";
import { TaskLabelsSkeleton } from "~/components/tasks/labels/task-labels-skeleton";
import { TaskPrioritySkeleton } from "~/components/tasks/priority/task-priority-skeleton";
import { TaskProjectSkeleton } from "~/components/tasks/project/task-project-skeleton";
import { ArchiveProjectsSkeleton } from "~/components/tasks/projects/archive-projects-skeleton";
import { ProjectCreateSkeleton } from "~/components/tasks/projects/project-create-skeleton";
import { ProjectsPageSkeleton } from "~/components/tasks/projects/projects-page-skeleton";
import { TaskRemindersSkeleton } from "~/components/tasks/reminders/task-reminders-skeleton";
import { SearchTasksPageSkeleton } from "~/components/tasks/search/search-tasks-page-skeleton";
import { TodayTasksSkeleton } from "~/components/tasks/today/today-tasks-skeleton";
import { CONTENT_BOTTOM_PADDING } from "~/lib/layout";

export function RouteSkeleton(): ReactElement {
  const { pathname } = useLocation();
  const isProjectsArchive =
    pathname === "/tasks/projects/archive" ||
    pathname === "/tasks/projects/archive/";
  const isProjects =
    pathname === "/tasks/projects" || pathname === "/tasks/projects/";
  const isProjectCreate =
    pathname === "/tasks/projects/new" ||
    pathname === "/tasks/projects/new/";
  const isProjectEdit = /^\/tasks\/projects\/[^/]+\/edit\/?$/.test(pathname);
  const isSearch = pathname.startsWith("/tasks/search");
  const isTaskReminders = /^\/tasks\/[^/]+\/reminders\/?$/.test(pathname);
  const isTaskPriority = /^\/tasks\/[^/]+\/priority\/?$/.test(pathname);
  const isTaskProject = /^\/tasks\/[^/]+\/project\/?$/.test(pathname);
  const isTaskLabels = /^\/tasks\/[^/]+\/labels\/?$/.test(pathname);
  const isTaskEdit = /^\/tasks\/[^/]+\/edit\/?$/.test(pathname);
  const isTaskDetail = pathname.startsWith("/tasks/") && !isSearch;

  if (pathname.startsWith("/tasks")) {
    return (
      <main className="flex flex-1 flex-col">
        <div
          className="flex flex-1 flex-col gap-2 px-4"
          style={{ paddingBottom: CONTENT_BOTTOM_PADDING }}
        >
          {isProjects ? (
            <ProjectsPageSkeleton />
          ) : isProjectsArchive ? (
            <ArchiveProjectsSkeleton />
          ) : isProjectEdit ? (
            <ProjectCreateSkeleton mode="edit" />
          ) : isProjectCreate ? (
            <ProjectCreateSkeleton />
          ) : isSearch ? (
            <SearchTasksPageSkeleton />
          ) : isTaskLabels ? (
            <TaskLabelsSkeleton />
          ) : isTaskProject ? (
            <TaskProjectSkeleton />
          ) : isTaskPriority ? (
            <TaskPrioritySkeleton />
          ) : isTaskReminders ? (
            <TaskRemindersSkeleton />
          ) : isTaskEdit ? (
            <TaskDetailSkeleton variant="edit" />
          ) : isTaskDetail ? (
            <TaskDetailSkeleton />
          ) : (
            <TodayTasksSkeleton />
          )}
        </div>
      </main>
    );
  }

  return (
    <main className="flex flex-1 flex-col">
      <HomeSkeleton />
    </main>
  );
}
