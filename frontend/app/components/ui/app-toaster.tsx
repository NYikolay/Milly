import { useEffect, useState } from "react";
import type { ComponentProps, ReactElement } from "react";
import { Toaster } from "sonner";

const TOAST_DURATION_MS = 3000;
const TOAST_EDGE_OFFSET = 15;
const TOAST_OFFSET = {
  top: "max(15px, var(--app-inset-top))",
  left: TOAST_EDGE_OFFSET,
  right: TOAST_EDGE_OFFSET,
};

export const APP_TOASTER_PROPS = {
  containerAriaLabel: "Уведомления",
  duration: TOAST_DURATION_MS,
  gap: 10,
  mobileOffset: TOAST_OFFSET,
  offset: TOAST_OFFSET,
  position: "top-center",
  toastOptions: {
    unstyled: true,
    classNames: {
      toast:
        "flex w-full items-center gap-[10px] rounded-[20px] border border-app-stroke bg-app-card p-[15px] shadow-[0_10px_30px_rgba(0,0,0,0.18)]",
      content: "flex min-w-0 flex-1 flex-col",
      title: "text-[15px] font-medium leading-[1.3] text-app-text",
      icon: "flex size-5 shrink-0 items-center justify-center text-app-success",
    },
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
 *     keep toasts below the Telegram content area.
 */
export function AppToaster(): ReactElement | null {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  if (!mounted) {
    return null;
  }

  return <Toaster {...APP_TOASTER_PROPS} />;
}
