import { useEffect } from "react";

import {
  computeViewportMetrics,
  resolveBaseHeight,
} from "~/lib/ui/viewport-metrics";

const TOAST_LAYOUT_INSET_PROPERTY = "--app-toast-layout-inset";

export function useToastLayoutInset(): void {
  useEffect(() => {
    const root = document.documentElement;
    const visualViewport = window.visualViewport;
    let baseHeight: number | null = null;
    let lastInset: number | null = null;

    const update = () => {
      const layoutHeight = window.innerHeight;
      const viewportHeight = visualViewport?.height ?? layoutHeight;
      const offsetTop = visualViewport?.offsetTop ?? 0;

      baseHeight = resolveBaseHeight(baseHeight, {
        layoutHeight,
        viewportHeight,
        offsetTop,
      });

      const { layoutInset } = computeViewportMetrics({
        baseHeight,
        layoutHeight,
        viewportHeight,
        offsetTop,
      });

      if (layoutInset !== lastInset) {
        lastInset = layoutInset;
        root.style.setProperty(
          TOAST_LAYOUT_INSET_PROPERTY,
          `${layoutInset}px`,
        );
      }
    };

    const handleOrientationChange = () => {
      baseHeight = null;
      lastInset = null;
      update();
    };

    visualViewport?.addEventListener("resize", update);
    visualViewport?.addEventListener("scroll", update);
    window.addEventListener("resize", update);
    window.addEventListener("orientationchange", handleOrientationChange);
    update();

    return () => {
      visualViewport?.removeEventListener("resize", update);
      visualViewport?.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
      window.removeEventListener("orientationchange", handleOrientationChange);
      root.style.removeProperty(TOAST_LAYOUT_INSET_PROPERTY);
    };
  }, []);
}
