import { matchesSearchQuery } from "~/lib/text-search";

import type { ProjectResponse } from "./types";

export function filterProjectsByName(
  projects: readonly ProjectResponse[],
  query: string,
): ProjectResponse[] {
  return projects.filter((project) => matchesSearchQuery(project.name, query));
}
