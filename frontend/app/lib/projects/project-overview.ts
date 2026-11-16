import { pluralizeRu } from "~/lib/tasks/pluralize";

import type { ProjectResponse } from "./types";

export interface ProjectOverviewStats {
  activeCount: number;
  plannedTasks: number;
  completedTasks: number;
}

export interface ProjectOverview {
  active: ProjectResponse[];
  archived: ProjectResponse[];
  stats: ProjectOverviewStats;
}

export interface ProjectCardSummary {
  subtitle: string;
  progressWidth: string;
  progressValue: number;
  progressMax: number;
}

export function buildProjectOverview(
  projects: readonly ProjectResponse[],
): ProjectOverview {
  const active = projects.filter((project) => project.archived_at === null);
  const archived = projects.filter((project) => project.archived_at !== null);

  return {
    active,
    archived,
    stats: {
      activeCount: active.length,
      plannedTasks: active.reduce(
        (total, project) => total + project.progress.remaining,
        0,
      ),
      completedTasks: archived.reduce(
        (total, project) => total + project.progress.completed,
        0,
      ),
    },
  };
}

export function getProjectCardSummary(
  project: ProjectResponse,
): ProjectCardSummary {
  const { total, completed, remaining } = project.progress;

  if (total === 0) {
    return {
      subtitle: "Задач нет",
      progressWidth: "4px",
      progressValue: 0,
      progressMax: 1,
    };
  }

  const progressValue = Math.min(total, Math.max(0, completed));

  if (remaining === 0) {
    return {
      subtitle: "Все задачи выполнены",
      progressWidth: "100%",
      progressValue,
      progressMax: total,
    };
  }

  const percent = Math.min(
    100,
    Math.max(0, Math.round((completed / total) * 100)),
  );

  return {
    subtitle: `${remaining} ${pluralizeRu(remaining, "задача", "задачи", "задач")} осталось`,
    progressWidth: `${percent}%`,
    progressValue,
    progressMax: total,
  };
}

export function getProjectProgressText(project: ProjectResponse): string {
  return `${project.progress.completed} из ${project.progress.total} выполнено`;
}

export function applyProjectArchived(
  projects: ProjectResponse[],
  projectId: number,
  archivedAt: string | null,
): ProjectResponse[] {
  if (!projects.some((project) => project.id === projectId)) {
    return projects;
  }

  return projects.map((project) =>
    project.id === projectId ? { ...project, archived_at: archivedAt } : project,
  );
}

export function removeProject(
  projects: ProjectResponse[],
  projectId: number,
): ProjectResponse[] {
  if (!projects.some((project) => project.id === projectId)) {
    return projects;
  }

  return projects.filter((project) => project.id !== projectId);
}
