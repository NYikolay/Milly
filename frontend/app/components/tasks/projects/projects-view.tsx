import type { ReactElement, ReactNode } from "react";

import { TaskSegments } from "~/components/tasks/task-segments";
import type { TaskSegmentId } from "~/components/tasks/task-segments";
import {
  CREATE_PROJECT_HINT,
  PROJECTS_EMPTY_TEXT,
  PROJECTS_STATS_PLANNED_LABEL,
  PROJECTS_SUBTITLE,
  PROJECTS_TITLE,
} from "~/lib/projects/project-copy";
import type { ProjectOverview } from "~/lib/projects/project-overview";
import type { ProjectResponse } from "~/lib/projects/types";

import { ArchiveProjectsRow } from "./archive-projects-row";
import { CreateProjectButton } from "./create-project-button";
import { EmptyProjectsCard } from "./empty-projects-card";
import { ProjectCard } from "./project-card";
import { ProjectStatsCard } from "./project-stats-card";
import { ProjectsSectionHeader } from "./projects-section-header";

export interface ProjectsViewProps {
  overview: ProjectOverview;
  showAll: boolean;
  openMenuProjectId: number | null;
  inlineError: ReactNode;
  onSelectSegment: (id: TaskSegmentId) => void;
  onCreate: () => void;
  onOpenArchive: () => void;
  onShowAll: () => void;
  onOpenMenu: (projectId: number) => void;
  onCloseMenu: () => void;
  onArchive: (projectId: number) => void;
  onDelete: (project: ProjectResponse) => void;
}

export function ProjectsView({
  overview,
  showAll,
  openMenuProjectId,
  inlineError,
  onSelectSegment,
  onCreate,
  onOpenArchive,
  onShowAll,
  onOpenMenu,
  onCloseMenu,
  onArchive,
  onDelete,
}: ProjectsViewProps): ReactElement {
  const visibleProjects = showAll
    ? overview.active
    : overview.active.slice(0, 4);
  const canShowAll = overview.active.length > 4 && !showAll;

  return (
    <div className="flex flex-1 flex-col gap-2">
      <div className="pb-[15px] pt-[15px]">
        <TaskSegments onSelect={onSelectSegment} value="projects" />
      </div>
      <div className="flex flex-col gap-[5px] px-[15px]">
        <h1 className="break-words text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-text">
          {PROJECTS_TITLE}
        </h1>
        <p className="text-[13px] leading-[1.4] text-app-text-secondary">
          {PROJECTS_SUBTITLE}
        </p>
      </div>
      {inlineError}
      <ProjectStatsCard
        activeCount={overview.stats.activeCount}
        secondaryLabel={PROJECTS_STATS_PLANNED_LABEL}
        secondaryValue={overview.stats.plannedTasks}
      />
      {overview.active.length === 0 ? (
        <>
          <section className="flex flex-col gap-2 pt-4">
            <ProjectsSectionHeader title="Мои проекты" />
            <EmptyProjectsCard text={PROJECTS_EMPTY_TEXT} />
          </section>
          <ArchiveProjectsRow
            count={overview.archived.length}
            onOpen={onOpenArchive}
          />
          <div className="flex flex-col gap-[10px]">
            <CreateProjectButton onCreate={onCreate} />
            <p className="text-[13px] leading-[1.4] text-app-text-secondary">
              {CREATE_PROJECT_HINT}
            </p>
          </div>
        </>
      ) : (
        <>
          <div className="flex flex-col gap-[10px]">
            <CreateProjectButton onCreate={onCreate} />
            <p className="text-[13px] leading-[1.4] text-app-text-secondary">
              {CREATE_PROJECT_HINT}
            </p>
          </div>
          <ArchiveProjectsRow
            count={overview.archived.length}
            onOpen={onOpenArchive}
          />
          <section className="flex flex-col gap-2 pt-4">
            <ProjectsSectionHeader
              onShowAll={canShowAll ? onShowAll : undefined}
              showAllCount={canShowAll ? overview.active.length : undefined}
              title="Мои проекты"
            />
            <div className="grid grid-cols-2 gap-x-[10px] gap-y-2">
              {visibleProjects.map((project) => (
                <ProjectCard
                  key={project.id}
                  menuMode="active"
                  menuOpen={openMenuProjectId === project.id}
                  onArchive={() => onArchive(project.id)}
                  onCloseMenu={onCloseMenu}
                  onDelete={() => onDelete(project)}
                  onOpenMenu={() => onOpenMenu(project.id)}
                  onUnarchive={() => undefined}
                  project={project}
                />
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
