import type { ReactElement } from "react";

export interface ProjectStatsCardProps {
  activeCount: number;
  secondaryValue: number;
  secondaryLabel: string;
}

export function ProjectStatsCard({
  activeCount,
  secondaryValue,
  secondaryLabel,
}: ProjectStatsCardProps): ReactElement {
  return (
    <div className="rounded-[20px] bg-app-card p-[15px]">
      <div className="flex min-h-[51px] items-center gap-[15px]">
        <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
          <span className="text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-text">
            {activeCount}
          </span>
          <span className="text-[12px] leading-[1.4] text-app-text-secondary">
            активных проекта
          </span>
        </div>
        <span aria-hidden="true" className="h-[51px] w-px bg-app-stroke" />
        <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
          <span className="text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-accent">
            {secondaryValue}
          </span>
          <span className="text-[12px] leading-[1.4] text-app-text-secondary">
            {secondaryLabel}
          </span>
        </div>
      </div>
    </div>
  );
}
