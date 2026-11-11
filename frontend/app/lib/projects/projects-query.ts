import { queryOptions, type QueryClient } from "@tanstack/react-query";

import {
  fetchProject,
  fetchProjectOverview,
  fetchProjects,
} from "./projects-api";

export const PROJECTS_QUERY_KEY = ["projects"] as const;
export const PROJECT_OVERVIEW_QUERY_KEY = ["projects", "overview"] as const;

export function projectDetailQueryKey(projectId: number) {
  return ["projects", "detail", projectId] as const;
}

export function projectDetailQueryOptions(projectId: number) {
  return queryOptions({
    queryKey: projectDetailQueryKey(projectId),
    queryFn: ({ signal }) => fetchProject(projectId, signal),
  });
}

export const projectsQueryOptions = queryOptions({
  queryKey: PROJECTS_QUERY_KEY,
  queryFn: ({ signal }) => fetchProjects(signal),
});

export const projectsOverviewQueryOptions = queryOptions({
  queryKey: PROJECT_OVERVIEW_QUERY_KEY,
  queryFn: ({ signal }) => fetchProjectOverview(signal),
});

export function invalidateProjectsSideEffects(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
  void queryClient.invalidateQueries({ queryKey: ["tasks"] });
  void queryClient.invalidateQueries({ queryKey: ["task-series"] });
}
