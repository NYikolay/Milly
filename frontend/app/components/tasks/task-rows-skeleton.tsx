import type { ReactElement } from "react";

import { Skeleton } from "~/components/ui/skeleton";
import { cn } from "~/lib/cn";

export interface TaskRowsSkeletonProps {
  rows: number;
}

export function TaskRowsSkeleton({
  rows,
}: TaskRowsSkeletonProps): ReactElement {
  return (
    <div className="flex flex-col rounded-[28px] bg-app-card px-[15px] py-[5px]">
      {Array.from({ length: rows }, (_, index) => (
        <div className="flex min-h-[86px] items-center gap-[12px]" key={index}>
          <Skeleton className="size-[35px] shrink-0 rounded-full" />
          <div
            className={cn(
              "flex min-w-0 flex-1 items-center gap-[12px] self-stretch",
              index < rows - 1 && "border-b border-app-stroke",
            )}
          >
            <div className="flex min-w-0 flex-1 flex-col gap-[6px]">
              <Skeleton className="h-[21px] w-2/3 rounded-[5px]" />
              <div className="flex min-w-0 items-center gap-[5px]">
                <Skeleton className="size-[28px] shrink-0 rounded-full" />
                <Skeleton className="h-[12px] w-1/3 rounded-[4px]" />
                <Skeleton className="h-[12px] w-[36px] shrink-0 rounded-[4px]" />
              </div>
            </div>
            <Skeleton className="size-[18px] shrink-0 rounded-full" />
          </div>
        </div>
      ))}
    </div>
  );
}
