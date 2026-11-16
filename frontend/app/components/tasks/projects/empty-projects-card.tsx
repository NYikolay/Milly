import type { ReactElement } from "react";

export interface EmptyProjectsCardProps {
  text: string;
}

export function EmptyProjectsCard({
  text,
}: EmptyProjectsCardProps): ReactElement {
  return (
    <div className="rounded-[20px] bg-app-card p-[15px]">
      <div className="flex min-h-[90px] flex-col items-center justify-center gap-[6px]">
        <span aria-hidden="true" className="text-[50px] leading-[1.3]">
          🫠
        </span>
        <p className="text-[15px] leading-[1.3] text-app-text-secondary">
          {text}
        </p>
      </div>
    </div>
  );
}
