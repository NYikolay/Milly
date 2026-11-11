import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { ApiError } from "~/lib/api/errors";
import { insertProjectSorted } from "~/lib/projects/project-create";
import {
  PROJECTS_QUERY_KEY,
  PROJECT_OVERVIEW_QUERY_KEY,
  projectDetailQueryKey,
} from "~/lib/projects/projects-query";
import { showProjectUpdatedToast } from "~/lib/projects/project-toasts";
import { updateProject } from "~/lib/projects/projects-api";
import type {
  ProjectResponse,
  ProjectUpdateInput,
} from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface UpdateProjectMutationOptions {
  mutationFn: (input: ProjectUpdateInput) => Promise<ProjectResponse>;
  onSuccess: (updated: ProjectResponse) => void;
  onError: (error: Error) => void;
}

export function createUpdateProjectMutationOptions({
  queryClient,
  haptics,
  projectId,
  onUpdated,
  onError,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  projectId: number;
  onUpdated: (updated: ProjectResponse) => void;
  onError: (error: Error) => void;
}): UpdateProjectMutationOptions {
  return {
    mutationFn: (input) => updateProject(projectId, input),
    onSuccess: (updated) => {
      queryClient.setQueryData(projectDetailQueryKey(projectId), updated);
      queryClient.setQueryData<ProjectResponse[]>(
        PROJECTS_QUERY_KEY,
        (current) =>
          current === undefined
            ? current
            : insertProjectSorted(current, updated),
      );
      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (current) =>
          current === undefined
            ? current
            : insertProjectSorted(current, updated),
      );
      void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
      haptics.notification("success");
      showProjectUpdatedToast();
      onUpdated(updated);
    },
    onError: (error) => {
      haptics.notification("error");

      if (error instanceof ApiError && error.status === 404) {
        void queryClient.invalidateQueries({
          queryKey: projectDetailQueryKey(projectId),
        });
        void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
      }

      onError(error);
    },
  };
}

export function useUpdateProject({
  projectId,
  onUpdated,
  onError,
}: {
  projectId: number;
  onUpdated: (updated: ProjectResponse) => void;
  onError: (error: Error) => void;
}): UseMutationResult<ProjectResponse, Error, ProjectUpdateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUpdateProjectMutationOptions({
      queryClient,
      haptics,
      projectId,
      onUpdated,
      onError,
    }),
  );
}
