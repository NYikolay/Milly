import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { removeProject } from "~/lib/projects/project-overview";
import { showProjectDeletedToast } from "~/lib/projects/project-toasts";
import { deleteProject } from "~/lib/projects/projects-api";
import {
  invalidateProjectsSideEffects,
  PROJECT_OVERVIEW_QUERY_KEY,
} from "~/lib/projects/projects-query";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface DeleteProjectMutationContext {
  previous: ProjectResponse[] | undefined;
}

export interface DeleteProjectMutationOptions {
  mutationFn: (projectId: number) => Promise<void>;
  onMutate: (projectId: number) => Promise<DeleteProjectMutationContext>;
  onError: (
    error: Error,
    projectId: number,
    context: DeleteProjectMutationContext | undefined,
  ) => void;
  onSuccess: () => void;
  onSettled: () => void;
}

function finishDeletion({
  queryClient,
  haptics,
  onDeleted,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  onDeleted: () => void;
}): void {
  haptics.notification("success");
  showProjectDeletedToast();
  onDeleted();
}

export function createDeleteProjectMutationOptions({
  queryClient,
  haptics,
  onDeleted,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  onDeleted: () => void;
}): DeleteProjectMutationOptions {
  return {
    mutationFn: (projectId) => deleteProject(projectId),
    onMutate: async (projectId) => {
      await queryClient.cancelQueries({ queryKey: PROJECT_OVERVIEW_QUERY_KEY });
      const previous = queryClient.getQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
      );

      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (projects) =>
          projects ? removeProject(projects, projectId) : projects,
      );

      return { previous };
    },
    onError: (error, _projectId, context) => {
      if (error instanceof ApiError && error.status === 404) {
        finishDeletion({ queryClient, haptics, onDeleted });
        return;
      }

      if (context?.previous !== undefined) {
        queryClient.setQueryData(
          PROJECT_OVERVIEW_QUERY_KEY,
          context.previous,
        );
      }

      haptics.notification("error");
    },
    onSuccess: () => finishDeletion({ queryClient, haptics, onDeleted }),
    onSettled: () => invalidateProjectsSideEffects(queryClient),
  };
}

export function useDeleteProject(
  onDeleted: () => void,
): UseMutationResult<void, Error, number> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createDeleteProjectMutationOptions({ queryClient, haptics, onDeleted }),
  );
}
