import type { ReactElement } from "react";

import { TaskRowsSkeleton } from "~/components/tasks/task-rows-skeleton";
import { Skeleton } from "~/components/ui/skeleton";
import { cn } from "~/lib/cn";

interface TaskGroupSkeletonProps {
  titleWidth: string;
  rows: number;
}

function TaskGroupSkeleton({
  titleWidth,
  rows,
}: TaskGroupSkeletonProps): ReactElement {
  return (
    <section className="flex flex-col gap-2 pt-[15px]">
      <Skeleton
        className={cn("mx-[15px] h-[19px] rounded-[6px]", titleWidth)}
      />
      <TaskRowsSkeleton rows={rows} />
    </section>
  );
}

export function TodayTasksSkeleton(): ReactElement {
  return (
    <div
      aria-busy="true"
      aria-label="Загружаем задачи"
      className="flex flex-1 flex-col gap-2"
      role="status"
    >
      <div className="pb-[15px] pt-[15px]">
        <Skeleton className="h-[50px] rounded-[28px]" />
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex flex-col gap-[5px] px-[15px]">
          <Skeleton className="h-[29px] w-2/3 rounded-[8px]" />
          <Skeleton className="h-[18px] w-1/3 rounded-[6px]" />
        </div>
        <div className="flex w-full flex-col gap-[10px] rounded-[28px] bg-app-card p-[15px]">
          <div className="flex items-start">
            <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
              <Skeleton className="h-[24px] w-1/2 rounded-[8px]" />
              <Skeleton className="h-[18px] w-2/3 rounded-[6px]" />
            </div>
            <Skeleton className="size-[35px] shrink-0 rounded-full" />
          </div>
          <Skeleton className="h-1 w-full rounded-[4px]" />
        </div>
      </div>

      <TaskGroupSkeleton rows={3} titleWidth="w-[72px]" />
      <TaskGroupSkeleton rows={2} titleWidth="w-[86px]" />
    </div>
  );
}
