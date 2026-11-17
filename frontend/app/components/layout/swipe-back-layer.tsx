import {
  animate,
  motion,
  useMotionValue,
  useReducedMotion,
  useTransform,
} from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { PropsWithChildren, ReactElement } from "react";
import { useLocation, useNavigate } from "react-router";

import { SwipeBackIndicator } from "~/components/layout/swipe-back-indicator";
import { shouldGoBack } from "~/lib/errors/navigation";
import {
  cancelSwipeBack,
  didSwipeBackActivate,
  isSwipeBackOverlayOpen,
  isSwipeBackRoute,
  isSwipeBackStart,
  moveSwipeBack,
  releaseSwipeBack,
  shouldDetachSwipeBackScrollGuard,
  shouldPreventSwipeBackTouchMove,
  startSwipeBack,
  swipeBackIndicatorProgress,
} from "~/lib/ui/swipe-back";
import type { SwipeBackGesture } from "~/lib/ui/swipe-back";
import { useTelegram } from "~/providers/telegram-provider";

const IDLE_GESTURE = cancelSwipeBack();
const HIDE_DURATION_SECONDS = 0.16;

export function SwipeBackLayer({ children }: PropsWithChildren): ReactElement {
  const navigate = useNavigate();
  const location = useLocation();
  const { haptics } = useTelegram();
  const reducedMotion = useReducedMotion();
  const [mounted, setMounted] = useState(false);
  const progress = useMotionValue(0);
  const opacity = useTransform(progress, [0, 1], [0, 1]);
  const scale = useTransform(progress, [0, 1], [0.8, 1]);
  const translateX = useTransform(progress, [0, 1], [-16, 0]);
  const gestureRef = useRef<SwipeBackGesture>(IDLE_GESTURE);
  const hideAnimationRef = useRef<ReturnType<typeof animate> | null>(null);
  const detachSwipeScrollGuardRef = useRef<(() => void) | null>(null);
  const locationRef = useRef(location.pathname);
  const navigateRef = useRef(navigate);
  const hapticsRef = useRef(haptics);

  locationRef.current = location.pathname;
  navigateRef.current = navigate;
  hapticsRef.current = haptics;

  function stopHideAnimation(): void {
    hideAnimationRef.current?.stop();
    hideAnimationRef.current = null;
  }

  function hideIndicator(): void {
    stopHideAnimation();
    hideAnimationRef.current = animate(progress, 0, {
      duration: HIDE_DURATION_SECONDS,
      ease: "easeOut",
    });
  }

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    function handleTouchMove(event: TouchEvent): void {
      const gesture = gestureRef.current;

      if (gesture.phase === "idle") {
        return;
      }

      const touch = event.touches[0];

      if (!touch) {
        return;
      }

      if (
        shouldPreventSwipeBackTouchMove(gesture, touch.clientX, touch.clientY)
      ) {
        event.preventDefault();
      }
    }

    function attachScrollGuard(): void {
      if (detachSwipeScrollGuardRef.current) {
        return;
      }

      document.addEventListener("touchmove", handleTouchMove, {
        passive: false,
      });
      detachSwipeScrollGuardRef.current = () => {
        document.removeEventListener("touchmove", handleTouchMove);
      };
    }

    function detachScrollGuard(): void {
      detachSwipeScrollGuardRef.current?.();
      detachSwipeScrollGuardRef.current = null;
    }

    function isEnabled(): boolean {
      return (
        isSwipeBackRoute(locationRef.current) &&
        shouldGoBack(window.history.state) &&
        !isSwipeBackOverlayOpen(document)
      );
    }

    function handlePointerDown(event: PointerEvent): void {
      if (
        !event.isPrimary ||
        (event.pointerType !== "touch" && event.pointerType !== "pen")
      ) {
        return;
      }

      if (gestureRef.current.phase !== "idle") {
        detachScrollGuard();
        gestureRef.current = cancelSwipeBack();
        hideIndicator();
      }

      if (!isSwipeBackStart(event.clientX) || !isEnabled()) {
        return;
      }

      gestureRef.current = startSwipeBack(
        event.pointerId,
        event.clientX,
        event.clientY,
        performance.now(),
      );
      attachScrollGuard();
    }

    function handlePointerMove(event: PointerEvent): void {
      const gesture = gestureRef.current;

      if (
        gesture.phase === "idle" ||
        gesture.pointerId !== event.pointerId
      ) {
        return;
      }

      const wasActive = gesture.phase === "active";
      const next = moveSwipeBack(
        gesture,
        event.pointerId,
        event.clientX,
        event.clientY,
      );

      gestureRef.current = next;

      if (next.phase === "active") {
        stopHideAnimation();

        if (didSwipeBackActivate(gesture, next)) {
          hapticsRef.current.impact("light");
        }

        progress.set(swipeBackIndicatorProgress(next.progress));
      } else {
        if (shouldDetachSwipeBackScrollGuard(next)) {
          detachScrollGuard();
        }

        if (wasActive) {
          hideIndicator();
        }
      }
    }

    function handlePointerUp(event: PointerEvent): void {
      const gesture = gestureRef.current;

      if (
        gesture.phase === "idle" ||
        gesture.pointerId !== event.pointerId
      ) {
        return;
      }

      const result = releaseSwipeBack(
        gesture,
        event.pointerId,
        event.clientX,
        event.clientY,
        performance.now(),
      );

      gestureRef.current = result.gesture;
      detachScrollGuard();
      hideIndicator();

      if (result.trigger && isEnabled()) {
        hapticsRef.current.selection();
        void navigateRef.current(-1);
      }
    }

    function handlePointerCancel(event: PointerEvent): void {
      if (gestureRef.current.pointerId !== event.pointerId) {
        return;
      }

      detachScrollGuard();
      gestureRef.current = cancelSwipeBack();
      hideIndicator();
    }

    function handleBlur(): void {
      if (gestureRef.current.phase === "idle") {
        return;
      }

      detachScrollGuard();
      gestureRef.current = cancelSwipeBack();
      hideIndicator();
    }

    const options: AddEventListenerOptions = { passive: true };

    document.addEventListener("pointerdown", handlePointerDown, options);
    document.addEventListener("pointermove", handlePointerMove, options);
    document.addEventListener("pointerup", handlePointerUp, options);
    document.addEventListener("pointercancel", handlePointerCancel, options);
    window.addEventListener("blur", handleBlur);

    return () => {
      detachScrollGuard();
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("pointermove", handlePointerMove);
      document.removeEventListener("pointerup", handlePointerUp);
      document.removeEventListener("pointercancel", handlePointerCancel);
      window.removeEventListener("blur", handleBlur);
    };
  }, [progress]);

  useEffect(() => {
    detachSwipeScrollGuardRef.current?.();
    detachSwipeScrollGuardRef.current = null;

    if (gestureRef.current.phase === "idle") {
      return;
    }

    gestureRef.current = cancelSwipeBack();
    hideIndicator();
  }, [location.pathname, progress]);

  useEffect(() => {
    return () => {
      stopHideAnimation();
    };
  }, []);

  return (
    <>
      {children}
      {mounted ? (
        <div
          aria-hidden="true"
          className="pointer-events-none fixed left-0 top-1/2 z-30 -translate-y-1/2"
          style={{ paddingLeft: "var(--app-inset-left)" }}
        >
          <motion.div
            style={{
              opacity,
              scale: reducedMotion ? 1 : scale,
              x: reducedMotion ? 0 : translateX,
            }}
          >
            <SwipeBackIndicator />
          </motion.div>
        </div>
      ) : null}
    </>
  );
}
