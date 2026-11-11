import type { ReactElement } from "react";

import { Skeleton } from "~/components/ui/skeleton";
import type { ProjectFormMode } from "~/lib/projects/project-create";

export interface ProjectCreateSkeletonProps {
  mode?: ProjectFormMode;
}

export function ProjectCreateSkeleton({
  mode = "create",
}: ProjectCreateSkeletonProps): ReactElement {
  return (
    <div
      aria-busy="true"
      aria-label={
        mode === "edit" ? "Загружаем проект" : "Загружаем создание проекта"
      }
      className="flex flex-1 flex-col gap-2"
      role="status"
    >
      <div className="pb-[15px] pt-[15px]">
        <Skeleton className="h-[50px] rounded-[36px]" />
      </div>
      <Skeleton className="h-[279px] w-full rounded-[25px]" />
      <Skeleton className="h-[105px] w-full rounded-[25px]" />
      <Skeleton className="h-[135px] w-full rounded-[25px]" />
      <Skeleton className="mt-auto h-[50px] w-full rounded-[25px]" />
    </div>
  );
}
