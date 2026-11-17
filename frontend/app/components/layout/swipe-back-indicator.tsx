import type { ReactElement } from "react";

import chevronLeftIcon from "~/assets/icons/chevron-left.svg";
import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";

export interface SwipeBackIndicatorProps {
  className?: string;
}

export function SwipeBackIndicator({
  className,
}: SwipeBackIndicatorProps): ReactElement {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "flex size-11 items-center justify-center rounded-full bg-app-icon-button text-app-icon",
        className,
      )}
    >
      <AssetIcon className="size-6" src={chevronLeftIcon} />
    </div>
  );
}
