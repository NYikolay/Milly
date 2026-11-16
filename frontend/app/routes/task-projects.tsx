import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { BottomNavigationDock } from "~/components/home/bottom-navigation-dock";
import { CreateProjectFab } from "~/components/tasks/projects/create-project-fab";
import { DeleteProjectModal } from "~/components/tasks/projects/delete-project-modal";
import { ProjectsErrorView } from "~/components/tasks/projects/projects-error-view";
import { ProjectsInlineError } from "~/components/tasks/projects/projects-inline-error";
import { ProjectsPageSkeleton } from "~/components/tasks/projects/projects-page-skeleton";
import { ProjectsView } from "~/components/tasks/projects/projects-view";
import { useArchiveProject } from "~/hooks/use-archive-project";
import { useBottomNavigation } from "~/hooks/use-bottom-navigation";
import { useProjectDeleteFlow } from "~/hooks/use-project-delete-flow";
import { useTaskSegmentNavigation } from "~/hooks/use-task-segment-navigation";
import { CONTENT_BOTTOM_PADDING_WITH_FAB } from "~/lib/layout";
import { buildProjectOverview } from "~/lib/projects/project-overview";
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
  const navigate = useNavigate();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();
  const query = useQuery(projectsOverviewQueryOptions);
  const archiveMutation = useArchiveProject();
  const [openMenuProjectId, setOpenMenuProjectId] = useState<number | null>(
    null,
  );
  const [showAll, setShowAll] = useState(false);
  const deleteFlow = useProjectDeleteFlow();

  const overview = useMemo(
    () => (query.data ? buildProjectOverview(query.data) : undefined),
    [query.data],
  );

  function handleCreate() {
    haptics.selection();
    void navigate("/tasks/projects/new");
  }

  function handleOpenArchive() {
    haptics.selection();
  }

  function handleOpenMenu(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(projectId);
  }

  function handleEdit(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(null);
    void navigate(`/tasks/projects/${projectId}/edit`);
  }

  function handleArchive(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(null);
    archiveMutation.mutate(projectId);
  }

  function handleDelete(project: ProjectResponse) {
    setOpenMenuProjectId(null);
    deleteFlow.openDelete(project);
  }

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        style={{ paddingBottom: CONTENT_BOTTOM_PADDING_WITH_FAB }}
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
            onEdit={handleEdit}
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
      <CreateProjectFab onClick={handleCreate} />
      <BottomNavigationDock active="tasks" onSelect={onSelectTab} />
      <DeleteProjectModal {...deleteFlow.modalProps} />
    </main>
  );
}
