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
        <Skeleton className="h-[50px] rounded-[28px]" />
      </div>
      <Skeleton className="h-[279px] w-full rounded-[28px]" />
      <div className="pt-[15px]">
        <div className="rounded-[28px] bg-app-card p-[15px]">
          <div className="grid grid-cols-[repeat(auto-fit,minmax(38px,1fr))] gap-[5px]">
            {Array.from({ length: 10 }, (_, index) => (
              <div className="flex justify-center" key={index}>
                <Skeleton className="size-10 rounded-full" />
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="pt-[15px]">
        <div className="rounded-[28px] bg-app-card p-[15px]">
          <div className="grid grid-cols-[repeat(auto-fit,minmax(35px,1fr))] gap-[10px]">
            {Array.from({ length: 22 }, (_, index) => (
              <div className="flex justify-center" key={index}>
                <Skeleton className="size-[35px] rounded-full" />
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="mt-auto pt-[15px]">
        <Skeleton className="h-[50px] w-full rounded-[28px]" />
      </div>
    </div>
  );
}
