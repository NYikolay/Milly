import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { DeleteProjectModal } from "~/components/tasks/projects/delete-project-modal";
import { ProjectsErrorView } from "~/components/tasks/projects/projects-error-view";
import { ProjectsInlineError } from "~/components/tasks/projects/projects-inline-error";
import { ProjectsPageSkeleton } from "~/components/tasks/projects/projects-page-skeleton";
import { ProjectsView } from "~/components/tasks/projects/projects-view";
import { useArchiveProject } from "~/hooks/use-archive-project";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import { useDeleteProject } from "~/hooks/use-delete-project";
import { useTaskSegmentNavigation } from "~/hooks/use-task-segment-navigation";
import { ApiError } from "~/lib/api/errors";
import { CONTENT_BOTTOM_PADDING } from "~/lib/layout";
import { buildProjectOverview } from "~/lib/projects/project-overview";
import { PROJECT_DELETE_ERROR } from "~/lib/projects/project-toasts";
import { projectsOverviewQueryOptions } from "~/lib/projects/projects-query";
import type { ProjectResponse } from "~/lib/projects/types";
import { useTelegram } from "~/providers/telegram-provider";
import type { Route } from "./+types/task-projects";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Проекты — Milly" },
    { name: "description", content: "Проекты в Milly" },
  ];
}

export default function TaskProjects() {
  const { haptics } = useTelegram();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();
  const query = useQuery(projectsOverviewQueryOptions);
  const archiveMutation = useArchiveProject();
  const [openMenuProjectId, setOpenMenuProjectId] = useState<number | null>(
    null,
  );
  const [deleteTarget, setDeleteTarget] = useState<ProjectResponse | null>(
    null,
  );
  const [showAll, setShowAll] = useState(false);
  const deleteMutation = useDeleteProject(() => setDeleteTarget(null));

  const overview = useMemo(
    () => (query.data ? buildProjectOverview(query.data) : undefined),
    [query.data],
  );

  function handleOpenArchive() {
    haptics.selection();
  }

  function handleOpenMenu(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(projectId);
  }

  function handleArchive(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(null);
    archiveMutation.mutate(projectId);
  }

  function handleDelete(project: ProjectResponse) {
    setOpenMenuProjectId(null);
    deleteMutation.reset();
    setDeleteTarget(project);
    haptics.selection();
  }

  const deleteError =
    deleteMutation.isError &&
    !(
      deleteMutation.error instanceof ApiError &&
      deleteMutation.error.status === 404
    )
      ? PROJECT_DELETE_ERROR
      : null;

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        style={{ paddingBottom: CONTENT_BOTTOM_PADDING }}
      >
        {query.isPending ? (
          <ProjectsPageSkeleton />
        ) : query.isError && overview === undefined ? (
          <ProjectsErrorView
            onRetry={() => void query.refetch()}
            onSelectSegment={onSelectSegment}
            variant="list"
          />
        ) : overview === undefined ? null : (
          <ProjectsView
            inlineError={
              query.isError ? (
                <ProjectsInlineError onRetry={() => void query.refetch()} />
              ) : null
            }
            onArchive={handleArchive}
            onCloseMenu={() => setOpenMenuProjectId(null)}
            onDelete={handleDelete}
            onOpenArchive={handleOpenArchive}
            onOpenMenu={handleOpenMenu}
            onSelectSegment={onSelectSegment}
            onShowAll={() => {
              haptics.selection();
              setShowAll(true);
            }}
            openMenuProjectId={openMenuProjectId}
            overview={overview}
            showAll={showAll}
          />
        )}
      </div>
      <BottomNavigationDock active="tasks" onSelect={onSelectTab} />
      <DeleteProjectModal
        error={deleteError}
        isPending={deleteMutation.isPending}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(deleteTarget.id);
        }}
        onOpenChange={(open) => {
          if (!open) {
            deleteMutation.reset();
            setDeleteTarget(null);
          }
        }}
        open={deleteTarget !== null}
        projectName={deleteTarget?.name ?? ""}
      />
    </main>
  );
}
