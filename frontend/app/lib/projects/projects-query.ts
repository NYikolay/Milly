import { queryOptions } from "@tanstack/react-query";

import { fetchProjectOverview, fetchProjects } from "./projects-api";

export const PROJECTS_QUERY_KEY = ["projects"] as const;
export const PROJECT_OVERVIEW_QUERY_KEY = ["projects", "overview"] as const;

export const projectsQueryOptions = queryOptions({
  queryKey: PROJECTS_QUERY_KEY,
  queryFn: ({ signal }) => fetchProjects(signal),
});

export const projectsOverviewQueryOptions = queryOptions({
  queryKey: PROJECT_OVERVIEW_QUERY_KEY,
  queryFn: ({ signal }) => fetchProjectOverview(signal),
});
