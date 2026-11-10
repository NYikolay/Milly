import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { ArchiveProjectsSkeleton } from "~/components/tasks/projects/archive-projects-skeleton";
import { ArchiveProjectsView } from "~/components/tasks/projects/archive-projects-view";
import { DeleteProjectModal } from "~/components/tasks/projects/delete-project-modal";
import { ProjectsErrorView } from "~/components/tasks/projects/projects-error-view";
import { ProjectsInlineError } from "~/components/tasks/projects/projects-inline-error";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import { useDeleteProject } from "~/hooks/use-delete-project";
import { useTaskSegmentNavigation } from "~/hooks/use-task-segment-navigation";
import { useTelegramBackButton } from "~/hooks/use-telegram-back-button";
import { useUnarchiveProject } from "~/hooks/use-archive-project";
import { ApiError } from "~/lib/api/errors";
import { shouldGoBack } from "~/lib/errors/navigation";
import { CONTENT_BOTTOM_PADDING } from "~/lib/layout";
import { buildProjectOverview } from "~/lib/projects/project-overview";
import { PROJECT_DELETE_ERROR } from "~/lib/projects/project-toasts";
import { projectsOverviewQueryOptions } from "~/lib/projects/projects-query";
import type { ProjectResponse } from "~/lib/projects/types";
import { useTelegram } from "~/providers/telegram-provider";
import type { Route } from "./+types/task-projects-archive";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Архив проектов — Milly" },
    { name: "description", content: "Архив проектов в Milly" },
  ];
}

export default function TaskProjectsArchive() {
  const { haptics } = useTelegram();
  const navigate = useNavigate();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();
  const query = useQuery(projectsOverviewQueryOptions);
  const unarchiveMutation = useUnarchiveProject();
  const [openMenuProjectId, setOpenMenuProjectId] = useState<number | null>(
    null,
  );
  const [deleteTarget, setDeleteTarget] = useState<ProjectResponse | null>(
    null,
  );
  const deleteMutation = useDeleteProject(() => setDeleteTarget(null));
  useTelegramBackButton(handleBack);

  const overview = useMemo(
    () => (query.data ? buildProjectOverview(query.data) : undefined),
    [query.data],
  );

  function handleBack() {
    haptics.selection();

    if (shouldGoBack(window.history.state)) {
      void navigate(-1);
      return;
    }

    void navigate("/tasks/projects");
  }

  function handleOpenMenu(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(projectId);
  }

  function handleUnarchive(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(null);
    unarchiveMutation.mutate(projectId);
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
          <ArchiveProjectsSkeleton />
        ) : query.isError && overview === undefined ? (
          <ProjectsErrorView
            onRetry={() => void query.refetch()}
            onSelectSegment={onSelectSegment}
            variant="archive"
          />
        ) : overview === undefined ? null : (
          <ArchiveProjectsView
            inlineError={
              query.isError ? (
                <ProjectsInlineError onRetry={() => void query.refetch()} />
              ) : null
            }
            onCloseMenu={() => setOpenMenuProjectId(null)}
            onDelete={handleDelete}
            onOpenMenu={handleOpenMenu}
            onSelectSegment={onSelectSegment}
            onUnarchive={handleUnarchive}
            openMenuProjectId={openMenuProjectId}
            overview={overview}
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
