import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { applyProjectArchived } from "~/lib/projects/project-overview";
import {
  showProjectArchivedToast,
  showProjectArchiveErrorToast,
  showProjectUnarchivedToast,
  showProjectUnarchiveErrorToast,
} from "~/lib/projects/project-toasts";
import {
  archiveProject,
  unarchiveProject,
} from "~/lib/projects/projects-api";
import {
  PROJECT_OVERVIEW_QUERY_KEY,
  PROJECTS_QUERY_KEY,
} from "~/lib/projects/projects-query";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface ProjectArchiveMutationContext {
  previous: ProjectResponse[] | undefined;
}

export interface ProjectArchiveMutationOptions {
  mutationFn: (projectId: number) => Promise<ProjectResponse>;
  onMutate: (projectId: number) => Promise<ProjectArchiveMutationContext>;
  onError: (
    error: Error,
    projectId: number,
    context: ProjectArchiveMutationContext | undefined,
  ) => void;
  onSuccess: (project: ProjectResponse) => void;
  onSettled: () => void;
}

function invalidateProjectSideEffects(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
  void queryClient.invalidateQueries({ queryKey: ["tasks"] });
  void queryClient.invalidateQueries({ queryKey: ["task-series"] });
}

function createProjectArchiveMutationOptions({
  queryClient,
  haptics,
  archivedAt,
  mutationFn,
  successToast,
  errorToast,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  archivedAt: string | null;
  mutationFn: (projectId: number) => Promise<ProjectResponse>;
  successToast: () => void;
  errorToast: () => void;
}): ProjectArchiveMutationOptions {
  return {
    mutationFn,
    onMutate: async (projectId) => {
      await queryClient.cancelQueries({ queryKey: PROJECT_OVERVIEW_QUERY_KEY });
      const previous = queryClient.getQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
      );

      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (projects) =>
          projects
            ? applyProjectArchived(projects, projectId, archivedAt)
            : projects,
      );

      return { previous };
    },
    onError: (error, projectId, context) => {
      if (error instanceof ApiError && error.status === 404) {
        void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
        return;
      }

      if (context?.previous !== undefined) {
        queryClient.setQueryData(
          PROJECT_OVERVIEW_QUERY_KEY,
          context.previous,
        );
      }

      haptics.notification("error");
      errorToast();
    },
    onSuccess: (project) => {
      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (projects) =>
          projects?.map((item) =>
            item.id === project.id ? project : item,
          ),
      );
      haptics.notification("success");
      successToast();
    },
    onSettled: () => invalidateProjectSideEffects(queryClient),
  };
}

export function createArchiveProjectMutationOptions({
  queryClient,
  haptics,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
}): ProjectArchiveMutationOptions {
  return createProjectArchiveMutationOptions({
    queryClient,
    haptics,
    archivedAt: new Date().toISOString(),
    mutationFn: archiveProject,
    successToast: showProjectArchivedToast,
    errorToast: showProjectArchiveErrorToast,
  });
}

export function createUnarchiveProjectMutationOptions({
  queryClient,
  haptics,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
}): ProjectArchiveMutationOptions {
  return createProjectArchiveMutationOptions({
    queryClient,
    haptics,
    archivedAt: null,
    mutationFn: unarchiveProject,
    successToast: showProjectUnarchivedToast,
    errorToast: showProjectUnarchiveErrorToast,
  });
}

export function useArchiveProject(): UseMutationResult<
  ProjectResponse,
  Error,
  number
> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createArchiveProjectMutationOptions({ queryClient, haptics }),
  );
}

export function useUnarchiveProject(): UseMutationResult<
  ProjectResponse,
  Error,
  number
> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUnarchiveProjectMutationOptions({ queryClient, haptics }),
  );
}
