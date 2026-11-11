import { apiRequest } from "~/lib/api/client";

import type {
  ProjectCreateInput,
  ProjectResponse,
  ProjectUpdateInput,
} from "./types";

interface ProjectsListResponse {
  items: ProjectResponse[];
  next_cursor: string | null;
}

export async function fetchProjects(
  signal?: AbortSignal,
): Promise<ProjectResponse[]> {
  const response = await apiRequest<ProjectsListResponse>(
    "/projects?limit=100",
    { signal },
  );
  return response.items;
}

export async function fetchProjectOverview(
  signal?: AbortSignal,
): Promise<ProjectResponse[]> {
  const response = await apiRequest<ProjectsListResponse>(
    "/projects?limit=100&include_archived=true",
    { signal },
  );

  return response.items;
}

export function createProject(
  input: ProjectCreateInput,
  signal?: AbortSignal,
): Promise<ProjectResponse> {
  return apiRequest<ProjectResponse>("/projects", {
    method: "POST",
    body: input,
    signal,
  });
}

export function fetchProject(
  projectId: number,
  signal?: AbortSignal,
): Promise<ProjectResponse> {
  return apiRequest<ProjectResponse>(`/projects/${projectId}`, { signal });
}

export function updateProject(
  projectId: number,
  input: ProjectUpdateInput,
  signal?: AbortSignal,
): Promise<ProjectResponse> {
  return apiRequest<ProjectResponse>(`/projects/${projectId}`, {
    method: "PATCH",
    body: input,
    signal,
  });
}

export function archiveProject(
  projectId: number,
  signal?: AbortSignal,
): Promise<ProjectResponse> {
  return apiRequest<ProjectResponse>(`/projects/${projectId}/archive`, {
    method: "POST",
    signal,
  });
}

export function unarchiveProject(
  projectId: number,
  signal?: AbortSignal,
): Promise<ProjectResponse> {
  return apiRequest<ProjectResponse>(`/projects/${projectId}/unarchive`, {
    method: "POST",
    signal,
  });
}

export function deleteProject(
  projectId: number,
  signal?: AbortSignal,
): Promise<void> {
  return apiRequest<void>(`/projects/${projectId}`, {
    method: "DELETE",
    signal,
  });
}
