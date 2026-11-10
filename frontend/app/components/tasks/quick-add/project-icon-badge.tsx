import type { ReactElement } from "react";

import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";

export type ProjectIconBadgeSize = "default" | "large";

export interface ProjectIconBadgeProps {
  icon: string;
  colorHex: string | null;
  className?: string;
  size?: ProjectIconBadgeSize;
}

export function ProjectIconBadge({
  icon,
  colorHex,
  className,
  size = "default",
}: ProjectIconBadgeProps): ReactElement {
  const isNoProject = colorHex === null;
  const isLarge = size === "large";

  return (
    <span
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full",
        isLarge ? "size-[75px] p-[12.5px]" : "size-7 p-[5px]",
        isNoProject ? "bg-app-track text-app-text" : "text-white",
        className,
      )}
      style={isNoProject ? undefined : { backgroundColor: colorHex }}
    >
      <AssetIcon className={isLarge ? "size-[50px]" : "size-4.5"} src={icon} />
    </span>
  );
}
