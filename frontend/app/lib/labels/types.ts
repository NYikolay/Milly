import type { ColorResponse } from "~/lib/colors/types";

export interface LabelCreateInput {
  name: string;
  color_id: number;
}

export interface LabelResponse {
  id: number;
  name: string;
  color: ColorResponse;
  created_at: string;
  updated_at: string;
}
