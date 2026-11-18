import { useEffect, useState } from "react";
import type { ComponentProps, ReactElement } from "react";
import { Toaster } from "sonner";

import cancelIcon from "~/assets/icons/cancel.svg?no-inline";
import circleCheckFilledIcon from "~/assets/icons/circle-check-filled.svg?no-inline";
import warningIcon from "~/assets/icons/warning.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import { useToastLayoutInset } from "~/hooks/use-toast-layout-inset";
import { cn } from "~/lib/cn";

const TOAST_DURATION_MS = 3000;
const TOAST_EDGE_OFFSET = 15;
const BOTTOM_NAV_HEIGHT = 65;
const BOTTOM_NAV_GAP = 14;
const TOAST_BOTTOM_INSET = BOTTOM_NAV_HEIGHT + BOTTOM_NAV_GAP;
const TOAST_OFFSET = {
  bottom: `calc(max(30px, var(--app-inset-bottom)) + ${TOAST_BOTTOM_INSET}px - var(--app-toast-layout-inset, 0px))`,
  left: TOAST_EDGE_OFFSET,
  right: TOAST_EDGE_OFFSET,
};

const TOAST_BADGE_CLASSES =
  "flex size-8 shrink-0 items-center justify-center rounded-full bg-app-accent-soft";

interface ToastBadgeProps {
  src: string;
  className: string;
}

function ToastBadge({ src, className }: ToastBadgeProps): ReactElement {
  return (
    <span className={TOAST_BADGE_CLASSES}>
      <AssetIcon className={cn("size-5", className)} src={src} />
    </span>
  );
}

const TOAST_ICONS = {
  success: (
    <ToastBadge className="text-app-success" src={circleCheckFilledIcon} />
  ),
  error: <ToastBadge className="text-app-destructive" src={cancelIcon} />,
  warning: <ToastBadge className="text-app-warning" src={warningIcon} />,
};

const TOAST_GLOW_BASE =
  "after:pointer-events-none after:absolute after:-top-3 after:-right-4 after:-bottom-3 after:-left-4 after:content-['']";

const TOAST_CLASS_NAMES = {
  toast:
    "relative flex min-h-[62px] w-full items-center gap-4 overflow-hidden rounded-[28px] bg-app-card px-4 py-3 shadow-[var(--app-toast-shadow)]",
  content: "flex min-w-0 flex-1 flex-col",
  title: "text-[15px] font-normal leading-[1.3] text-app-text",
  description: "text-[13px] leading-[1.4] text-app-text-secondary",
  icon: "flex shrink-0",
  success: `${TOAST_GLOW_BASE} after:[background-image:radial-gradient(106px_at_32px_41px,var(--app-toast-success-glow),transparent)]`,
  warning: `${TOAST_GLOW_BASE} after:[background-image:radial-gradient(106px_at_32px_41px,var(--app-toast-warning-glow),transparent)]`,
  error: `${TOAST_GLOW_BASE} after:[background-image:radial-gradient(120px_at_32px_32px,var(--app-toast-error-glow),transparent)]`,
};

export const APP_TOASTER_PROPS = {
  containerAriaLabel: "Уведомления",
  duration: TOAST_DURATION_MS,
  gap: 10,
  icons: TOAST_ICONS,
  mobileOffset: TOAST_OFFSET,
  offset: TOAST_OFFSET,
  position: "bottom-center",
  toastOptions: {
    unstyled: true,
    classNames: TOAST_CLASS_NAMES,
  },
} satisfies Omit<ComponentProps<typeof Toaster>, "children">;

/**
 * Renders the global sonner toaster config once the client is hydrated.
 *
 * Purpose:
 *     Shows app-wide toasts at the top of the viewport without breaking SSR.
 *
 * Returns:
 *     ReactElement | null: The configured `Toaster`, or `null` during SSR.
 *
 * Notes:
 *     Placement and spacing live in `APP_TOASTER_PROPS`; safe-area offsets
 *     keep toasts above the Telegram bottom inset. Each type keeps its own
 *     icon badge and radial color wash over the card content.
 */
export function AppToaster(): ReactElement | null {
  const [mounted, setMounted] = useState(false);
  useToastLayoutInset();

  useEffect(() => {
    setMounted(true);
  }, []);

  if (!mounted) {
    return null;
  }

  return <Toaster {...APP_TOASTER_PROPS} />;
}
