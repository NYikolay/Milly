import type { ReactElement } from "react";

import { Skeleton } from "~/components/ui/skeleton";

export function ProjectsPageSkeleton(): ReactElement {
  return (
    <div
      aria-busy="true"
      aria-label="Загружаем проекты"
      className="flex flex-1 flex-col gap-2"
      role="status"
    >
      <div className="pb-[15px] pt-[15px]">
        <Skeleton className="h-[50px] rounded-[36px]" />
      </div>

      <div className="flex flex-col gap-[5px] px-[15px]">
        <Skeleton className="h-[29px] w-2/3 rounded-[8px]" />
        <Skeleton className="h-[18px] w-1/3 rounded-[6px]" />
      </div>

      <Skeleton className="h-[81px] w-full rounded-[25px]" />

      <div className="flex flex-col gap-[10px]">
        <Skeleton className="h-[50px] w-full rounded-[25px]" />
        <Skeleton className="h-[18px] w-2/3 rounded-[6px]" />
      </div>

      <Skeleton className="h-[50px] w-full rounded-[25px]" />

      <section className="flex flex-col gap-2 pt-4">
        <Skeleton className="mx-[15px] h-[18px] w-1/3 rounded-[6px]" />
        <div className="grid grid-cols-2 gap-x-[10px] gap-y-2">
          {Array.from({ length: 4 }, (_, index) => (
            <Skeleton className="min-h-[165px] rounded-[25px]" key={index} />
          ))}
        </div>
      </section>
    </div>
  );
}
