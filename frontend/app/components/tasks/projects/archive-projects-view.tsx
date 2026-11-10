import type { ReactElement, ReactNode } from "react";

import { TaskSegments } from "~/components/tasks/task-segments";
import type { TaskSegmentId } from "~/components/tasks/task-segments";
import type { ProjectOverview } from "~/lib/projects/project-overview";
import type { ProjectResponse } from "~/lib/projects/types";

import { EmptyProjectsCard } from "./empty-projects-card";
import { ProjectCard } from "./project-card";
import { ProjectStatsCard } from "./project-stats-card";
import { ProjectsSectionHeader } from "./projects-section-header";

const ARCHIVE_PROJECTS_TITLE = "Архив проектов";
const ARCHIVE_PROJECTS_SUBTITLE =
  "Тут хранятся архивы ваших проектов, при необходимости вы можете их восстановить.";
const ARCHIVE_PROJECTS_EMPTY_TEXT = "Архив проектов пуст";
const ARCHIVE_PROJECTS_STATS_LABEL = "выполненных задач";

export interface ArchiveProjectsViewProps {
  overview: ProjectOverview;
  openMenuProjectId: number | null;
  inlineError: ReactNode;
  onSelectSegment: (id: TaskSegmentId) => void;
  onOpenMenu: (projectId: number) => void;
  onCloseMenu: () => void;
  onUnarchive: (projectId: number) => void;
  onDelete: (project: ProjectResponse) => void;
}

export function ArchiveProjectsView({
  overview,
  openMenuProjectId,
  inlineError,
  onSelectSegment,
  onOpenMenu,
  onCloseMenu,
  onUnarchive,
  onDelete,
}: ArchiveProjectsViewProps): ReactElement {
  const hasArchivedProjects = overview.archived.length > 0;

  return (
    <div className="flex flex-1 flex-col gap-2">
      <div className="pb-[15px] pt-[15px]">
        <TaskSegments onSelect={onSelectSegment} value="projects" />
      </div>
      <div className="flex flex-col gap-[5px] px-[15px]">
        <h1 className="break-words text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-text">
          {ARCHIVE_PROJECTS_TITLE}
        </h1>
        <p className="text-[13px] leading-[1.4] text-app-text-secondary">
          {ARCHIVE_PROJECTS_SUBTITLE}
        </p>
      </div>
      {inlineError}
      {hasArchivedProjects ? (
        <ProjectStatsCard
          activeCount={overview.stats.activeCount}
          secondaryLabel={ARCHIVE_PROJECTS_STATS_LABEL}
          secondaryValue={overview.stats.completedTasks}
        />
      ) : null}
      <section className="flex flex-col gap-2 pt-4">
        <ProjectsSectionHeader title="Проекты" />
        {hasArchivedProjects ? (
          <div className="grid grid-cols-2 gap-x-[10px] gap-y-2">
            {overview.archived.map((project) => (
              <ProjectCard
                key={project.id}
                menuMode="archived"
                menuOpen={openMenuProjectId === project.id}
                onArchive={() => undefined}
                onCloseMenu={onCloseMenu}
                onDelete={() => onDelete(project)}
                onOpenMenu={() => onOpenMenu(project.id)}
                onUnarchive={() => onUnarchive(project.id)}
                project={project}
              />
            ))}
          </div>
        ) : (
          <EmptyProjectsCard text={ARCHIVE_PROJECTS_EMPTY_TEXT} />
        )}
      </section>
    </div>
  );
}
