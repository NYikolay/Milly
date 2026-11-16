import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { insertProjectSorted } from "~/lib/projects/project-create";
import { createProject } from "~/lib/projects/projects-api";
import { showProjectCreatedToast } from "~/lib/projects/project-toasts";
import {
  PROJECT_OVERVIEW_QUERY_KEY,
  PROJECTS_QUERY_KEY,
} from "~/lib/projects/projects-query";
import type {
  ProjectCreateInput,
  ProjectResponse,
} from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface CreateProjectMutationOptions {
  mutationFn: (input: ProjectCreateInput) => Promise<ProjectResponse>;
  onSuccess: (created: ProjectResponse) => void;
  onError: (error: Error) => void;
}

export function createCreateProjectMutationOptions({
  queryClient,
  haptics,
  onCreated,
  onError,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  onCreated: (created: ProjectResponse) => void;
  onError: (error: Error) => void;
}): CreateProjectMutationOptions {
  return {
    mutationFn: (input) => createProject(input),
    onSuccess: (created) => {
      queryClient.setQueryData<ProjectResponse[]>(
        PROJECTS_QUERY_KEY,
        (current) =>
          current === undefined
            ? current
            : insertProjectSorted(current, created),
      );
      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (current) =>
          current === undefined
            ? current
            : insertProjectSorted(current, created),
      );
      void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
      haptics.notification("success");
      showProjectCreatedToast();
      onCreated(created);
    },
    onError: (error) => {
      haptics.notification("error");
      onError(error);
    },
  };
}

export function useCreateProject({
  onCreated,
  onError,
}: {
  onCreated: (created: ProjectResponse) => void;
  onError: (error: Error) => void;
}): UseMutationResult<ProjectResponse, Error, ProjectCreateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createCreateProjectMutationOptions({
      queryClient,
      haptics,
      onCreated,
      onError,
    }),
  );
}
