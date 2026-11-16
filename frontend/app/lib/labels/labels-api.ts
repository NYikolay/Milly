import { apiRequest } from "~/lib/api/client";

import type { LabelCreateInput, LabelResponse } from "./types";

interface LabelsListResponse {
  items: LabelResponse[];
}

export async function fetchLabels(
  signal?: AbortSignal,
): Promise<LabelResponse[]> {
  const response = await apiRequest<LabelsListResponse>("/labels", { signal });

  return response.items;
}

export function createLabel(
  input: LabelCreateInput,
  signal?: AbortSignal,
): Promise<LabelResponse> {
  return apiRequest<LabelResponse>("/labels", {
    method: "POST",
    body: input,
    signal,
  });
}
