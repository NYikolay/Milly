import {
  useMutation,
  useQueryClient,
  type QueryClient,
  type UseMutationResult,
} from "@tanstack/react-query";

import { insertLabelSorted } from "~/lib/labels/label-create";
import { createLabel } from "~/lib/labels/labels-api";
import { showLabelCreatedToast } from "~/lib/labels/label-toasts";
import { LABELS_QUERY_KEY } from "~/lib/labels/labels-query";
import type {
  LabelCreateInput,
  LabelResponse,
} from "~/lib/labels/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";
import { useTelegram } from "~/providers/telegram-provider";

export interface CreateLabelMutationOptions {
  mutationFn: (input: LabelCreateInput) => Promise<LabelResponse>;
  onSuccess: (created: LabelResponse) => void;
  onError: (error: Error) => void;
}

export function createCreateLabelMutationOptions({
  queryClient,
  haptics,
  onCreated,
  onError,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  onCreated: (created: LabelResponse) => void;
  onError: (error: Error) => void;
}): CreateLabelMutationOptions {
  return {
    mutationFn: (input) => createLabel(input),
    onSuccess: (created) => {
      queryClient.setQueryData<LabelResponse[]>(
        LABELS_QUERY_KEY,
        (current) =>
          current === undefined
            ? current
            : insertLabelSorted(current, created),
      );
      void queryClient.invalidateQueries({ queryKey: LABELS_QUERY_KEY });
      haptics.notification("success");
      showLabelCreatedToast();
      onCreated(created);
    },
    onError: (error) => {
      haptics.notification("error");
      onError(error);
    },
  };
}

export function useCreateLabel({
  onCreated,
  onError,
}: {
  onCreated: (created: LabelResponse) => void;
  onError: (error: Error) => void;
}): UseMutationResult<LabelResponse, Error, LabelCreateInput> {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createCreateLabelMutationOptions({
      queryClient,
      haptics,
      onCreated,
      onError,
    }),
  );
}
