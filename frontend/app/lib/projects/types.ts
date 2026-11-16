import type { ColorResponse } from "~/lib/colors/types";

export interface ProjectProgress {
  total: number;
  completed: number;
  remaining: number;
}

export interface ProjectResponse {
  id: number;
  name: string;
  description: string | null;
  icon: string | null;
  color: ColorResponse;
  progress: ProjectProgress;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectCreateInput {
  name: string;
  description: string | null;
  color_id: number;
  icon: string;
}

export type ProjectUpdateInput = Partial<ProjectCreateInput>;
