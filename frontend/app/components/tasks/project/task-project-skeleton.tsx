import type { ReactElement } from "react";

import { Skeleton } from "~/components/ui/skeleton";

export function TaskProjectSkeleton(): ReactElement {
  return (
    <div
      aria-busy="true"
      aria-label="Загружаем проект"
      className="flex flex-1 flex-col gap-2"
      role="status"
    >
      <div className="px-[15px] pt-[15px]">
        <Skeleton className="h-[29px] w-[60%] rounded-[6px]" />
      </div>

      <div className="px-[15px]">
        <Skeleton className="h-[13px] w-[90%] rounded-[4px]" />
      </div>

      <div className="py-[15px]">
        <Skeleton className="h-[45px] w-full rounded-[28px]" />
      </div>

      <div className="px-[15px]">
        <Skeleton className="h-[13px] w-3/4 rounded-[4px]" />
      </div>

      <Skeleton className="h-[265px] w-full rounded-[28px]" />

      <div className="flex flex-col gap-[5px] px-[15px]">
        <Skeleton className="h-[13px] w-full rounded-[4px]" />
        <Skeleton className="h-[13px] w-2/3 rounded-[4px]" />
      </div>
    </div>
  );
}
