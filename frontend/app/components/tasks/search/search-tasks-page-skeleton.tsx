import type { ReactElement } from "react";

import { Skeleton } from "~/components/ui/skeleton";
import { cn } from "~/lib/cn";

import { SearchTasksSkeleton } from "./search-tasks-skeleton";

const FILTER_CHIP_WIDTHS = ["w-[118px]", "w-[86px]", "w-[132px]"];

export function SearchTasksPageSkeleton(): ReactElement {
  return (
    <div className="flex flex-1 flex-col gap-2">
      <div aria-hidden="true" className="flex flex-col gap-2">
        <div className="pb-[15px] pt-[15px]">
          <Skeleton className="h-[50px] rounded-[28px]" />
        </div>

        <Skeleton className="h-[45px] w-full rounded-[28px]" />

        <div className="flex shrink-0 touch-pan-x gap-[5px] overflow-x-auto pt-[5px] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          <Skeleton className="size-[45px] shrink-0 rounded-[50px]" />
          {FILTER_CHIP_WIDTHS.map((width) => (
            <Skeleton
              className={cn("h-[45px] shrink-0 rounded-[28px]", width)}
              key={width}
            />
          ))}
        </div>

        <div className="relative overflow-hidden rounded-[28px] bg-app-card px-[15px] pt-[15px] pb-[15px]">
          <div className="-mx-[15px] flex gap-[10px] overflow-x-auto px-[15px] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            {Array.from({ length: 6 }, (_, index) => (
              <Skeleton
                className="h-[62px] w-[56px] shrink-0 rounded-[18px]"
                key={index}
              />
            ))}
          </div>
          <div className="mt-[15px] flex items-center justify-between">
            <Skeleton className="h-[21px] w-[143px] rounded-[6px]" />
            <Skeleton className="h-[21px] w-[111px] rounded-[6px]" />
          </div>
        </div>
      </div>

      <SearchTasksSkeleton />
    </div>
  );
}
