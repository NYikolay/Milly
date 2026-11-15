import { useEffect, useId, useReducer, useRef, useState } from "react";
import type {
  ButtonHTMLAttributes,
  FocusEvent,
  PointerEvent as ReactPointerEvent,
  ReactElement,
  ReactNode,
  RefObject,
} from "react";
import {
  animate,
  motion,
  useDragControls,
  useMotionTemplate,
  useMotionValue,
  useReducedMotion,
} from "motion/react";
import type { MotionStyle, MotionValue } from "motion/react";

import { Modal } from "~/components/ui/modal";
import { SheetHeader } from "~/components/ui/sheet-header";
import { useKeyboardViewport } from "~/hooks/use-keyboard-viewport";
import { cn } from "~/lib/cn";
import { computeFocusScrollDelta } from "~/lib/ui/focus-scroll";
import {
  initialKeyboardMotion,
  reduceKeyboardMotion,
} from "~/lib/ui/keyboard-motion";

const EXPANDED_FOOTER_ALLOWANCE_PX = 60;
const KEYBOARD_TRANSITION_MS = 450;
const KEYBOARD_ZERO_CONFIRM_MS = 120;
const KEYBOARD_PREANNOUNCE_RATIO = 0.33;
const KEYBOARD_PREANNOUNCE_FALLBACK_PX = 200;
const KEYBOARD_OFFSET_SPRING = {
  type: "spring",
  stiffness: 500,
  damping: 45,
  mass: 0.8,
} as const;
const KEYBOARD_CATCH_UP_SPRING = {
  type: "spring",
  stiffness: 1200,
  damping: 65,
  mass: 0.5,
} as const;
const NON_TEXT_INPUT_TYPES = new Set([
  "button",
  "checkbox",
  "color",
  "date",
  "datetime-local",
  "file",
  "hidden",
  "image",
  "month",
  "radio",
  "range",
  "reset",
  "submit",
  "time",
  "week",
]);

let rememberedKeyboardInset = 0;

function isTextEntry(element: Element | null): boolean {
  if (element instanceof HTMLTextAreaElement) {
    return true;
  }

  if (element instanceof HTMLInputElement) {
    return !NON_TEXT_INPUT_TYPES.has(element.type);
  }

  return element instanceof HTMLElement && element.isContentEditable;
}

function canPreannounceKeyboard(): boolean {
  return typeof navigator !== "undefined" && navigator.maxTouchPoints > 0;
}

export interface KeyboardSpacerProps {
  offset: MotionValue<number>;
}

export function KeyboardSpacer({ offset }: KeyboardSpacerProps): ReactElement {
  return (
    <motion.div
      aria-hidden="true"
      className="shrink-0"
      data-keyboard-spacer=""
      style={{ height: offset }}
    />
  );
}

export interface BottomSheetFooterProps {
  children: ReactNode;
  className?: string;
}

export function BottomSheetFooter({
  children,
  className,
}: BottomSheetFooterProps): ReactElement {
  return (
    <div
      className={cn(
        "sticky z-10 mt-auto -mx-[15px] bg-app-card px-[15px] pb-[15px] pt-[15px]",
        className,
      )}
      style={{ bottom: "var(--sheet-footer-offset, 0px)" }}
    >
      {children}
    </div>
  );
}

function getVisibleViewportBounds(): { top: number; bottom: number } {
  const visualViewport = window.visualViewport;

  if (!visualViewport) {
    return { top: 0, bottom: window.innerHeight };
  }

  return {
    top: visualViewport.offsetTop,
    bottom: visualViewport.offsetTop + visualViewport.height,
  };
}

function scrollFocusedElementIntoView(container: HTMLElement) {
  const active = document.activeElement;

  if (!(active instanceof HTMLElement) || !container.contains(active)) {
    return;
  }

  const containerRect = container.getBoundingClientRect();
  const elementRect = active.getBoundingClientRect();
  const viewport = getVisibleViewportBounds();
  const delta = computeFocusScrollDelta({
    elementTop: elementRect.top,
    elementBottom: elementRect.bottom,
    containerTop: containerRect.top,
    containerBottom: containerRect.bottom,
    visibleTop: viewport.top,
    visibleBottom: viewport.bottom,
  });

  if (delta !== 0) {
    container.scrollBy({ top: delta });
  }
}

export interface BottomSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
  describedBy?: string;
  initialFocusRef?: RefObject<HTMLElement | null>;
  panelClassName?: string;
  bodyClassName?: string;
  closeOnOverlayClick?: boolean;
  closeOnEscape?: boolean;
  onBack?: () => void;
  panelHeight?: number | "auto";
  panelAnimateLayout?: boolean;
  expanded?: boolean;
  swipeToClose?: boolean;
  showCloseButton?: boolean;
}

export function BottomSheet({
  open,
  onOpenChange,
  title,
  children,
  footer,
  describedBy,
  initialFocusRef,
  panelClassName,
  bodyClassName,
  closeOnOverlayClick,
  closeOnEscape,
  onBack,
  panelHeight = "auto",
  panelAnimateLayout = false,
  expanded = false,
  swipeToClose = false,
  showCloseButton = false,
}: BottomSheetProps): ReactElement {
  const titleId = useId();
  const dragControls = useDragControls();
  const [bodyScrollable, setBodyScrollable] = useState(false);
  const keyboard = useKeyboardViewport(open);
  const shouldReduceMotion = useReducedMotion();
  const [keyboardMotion, dispatchKeyboardMotion] = useReducer(
    reduceKeyboardMotion,
    keyboard.keyboardInset,
    (inset) => ({ ...initialKeyboardMotion, target: inset }),
  );
  const keyboardOffset = useMotionValue(keyboard.keyboardInset);
  const footerOffset = useMotionTemplate`${keyboardOffset}px`;
  const { target: keyboardTarget, transition: keyboardTransition } =
    keyboardMotion;
  const keyboardOpen = keyboard.keyboardInset > 0;
  const bottomPadding = expanded
    ? "var(--app-inset-bottom)"
    : "max(15px, var(--app-inset-bottom))";
  const expandedTopPadding = "max(15px, var(--app-inset-top))";
  const stableHeight =
    keyboard.baseHeight !== null
      ? `${keyboard.baseHeight}px`
      : "var(--tg-viewport-stable-height, 100dvh)";
  const panelMaxHeight = `calc(${stableHeight} - var(--app-inset-top) - var(--app-inset-bottom) - 90px)`;
  const expandedHeightAllowance =
    expanded && footer != null
      ? ` - ${EXPANDED_FOOTER_ALLOWANCE_PX}px`
      : "";
  const expandedHeight = `calc(${stableHeight} - ${expandedTopPadding} - var(--app-inset-bottom)${expandedHeightAllowance})`;
  const bodyRef = useRef<HTMLDivElement>(null);
  const focusFrameRef = useRef(0);
  const blurFrameRef = useRef(0);

  useEffect(() => {
    return () => {
      window.cancelAnimationFrame(focusFrameRef.current);
      window.cancelAnimationFrame(blurFrameRef.current);
    };
  }, []);

  useEffect(() => {
    if (!open) {
      dispatchKeyboardMotion({ type: "reset" });
    }
  }, [open]);

  useEffect(() => {
    const inset = keyboard.keyboardInset;

    if (inset > 0) {
      rememberedKeyboardInset = inset;
    }

    if (!open) {
      return;
    }

    if (inset > 0) {
      dispatchKeyboardMotion({
        type: "measure",
        inset,
        now: performance.now(),
      });
      return;
    }

    const timer = window.setTimeout(() => {
      dispatchKeyboardMotion({
        type: "measure",
        inset: 0,
        now: performance.now(),
      });
    }, KEYBOARD_ZERO_CONFIRM_MS);

    return () => window.clearTimeout(timer);
  }, [keyboard.keyboardInset, open]);

  useEffect(() => {
    if (Math.abs(keyboardOffset.get() - keyboardTarget) < 0.5) {
      return;
    }

    if (shouldReduceMotion) {
      keyboardOffset.set(keyboardTarget);
      return;
    }

    const controls = animate(
      keyboardOffset,
      keyboardTarget,
      keyboardTransition === "catch-up"
        ? KEYBOARD_CATCH_UP_SPRING
        : KEYBOARD_OFFSET_SPRING,
    );

    return () => controls.stop();
  }, [
    keyboardTarget,
    keyboardTransition,
    keyboardOffset,
    shouldReduceMotion,
  ]);

  useEffect(() => {
    if (!open) {
      return;
    }

    const frame = window.requestAnimationFrame(() => {
      const body = bodyRef.current;

      if (body) {
        scrollFocusedElementIntoView(body);
      }
    });

    return () => window.cancelAnimationFrame(frame);
  }, [open, keyboard.keyboardInset, keyboard.viewportHeight]);

  useEffect(() => {
    if (!open || !swipeToClose) {
      setBodyScrollable(false);
      return;
    }

    let observer: ResizeObserver | null = null;

    const frame = window.requestAnimationFrame(() => {
      const body = bodyRef.current;

      if (!body) {
        return;
      }

      const update = () => {
        setBodyScrollable(body.scrollHeight - body.clientHeight > 1);
      };

      update();

      if (typeof ResizeObserver === "undefined") {
        return;
      }

      observer = new ResizeObserver(update);
      observer.observe(body);

      for (const child of Array.from(body.children)) {
        observer.observe(child);
      }
    });

    return () => {
      window.cancelAnimationFrame(frame);
      observer?.disconnect();
    };
  }, [open, swipeToClose, keyboard.keyboardInset]);

  function handleBodyFocus(event: FocusEvent<HTMLDivElement>) {
    const target = event.target;

    if (!(target instanceof HTMLElement)) {
      return;
    }

    if (isTextEntry(target)) {
      window.cancelAnimationFrame(blurFrameRef.current);
      dispatchKeyboardMotion({
        type: "focus",
        inset: keyboard.keyboardInset,
        cachedInset: rememberedKeyboardInset,
        canPreannounce: canPreannounceKeyboard(),
        preannounceInset:
          keyboard.baseHeight !== null
            ? Math.round(keyboard.baseHeight * KEYBOARD_PREANNOUNCE_RATIO)
            : KEYBOARD_PREANNOUNCE_FALLBACK_PX,
        transitionMs: KEYBOARD_TRANSITION_MS,
        now: performance.now(),
      });
    }

    window.cancelAnimationFrame(focusFrameRef.current);
    focusFrameRef.current = window.requestAnimationFrame(() => {
      const body = bodyRef.current;

      if (body && document.activeElement === target) {
        scrollFocusedElementIntoView(body);
      }
    });
  }

  function handleBodyBlur(event: FocusEvent<HTMLDivElement>) {
    const target = event.target;

    if (!(target instanceof HTMLElement) || !isTextEntry(target)) {
      return;
    }

    window.cancelAnimationFrame(blurFrameRef.current);
    blurFrameRef.current = window.requestAnimationFrame(() => {
      const body = bodyRef.current;
      const active = document.activeElement;

      if (
        body &&
        active instanceof HTMLElement &&
        body.contains(active) &&
        isTextEntry(active)
      ) {
        return;
      }

      dispatchKeyboardMotion({ type: "blur" });
    });
  }

  function handleHeaderPointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    if (!swipeToClose || event.button !== 0) {
      return;
    }

    const target = event.target;

    if (target instanceof Element && target.closest("button")) {
      return;
    }

    dragControls.start(event);
  }

  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      variant="sheet"
      labelledBy={titleId}
      describedBy={describedBy}
      initialFocusRef={initialFocusRef}
      closeOnOverlayClick={closeOnOverlayClick}
      closeOnEscape={closeOnEscape}
      className="fixed inset-x-0 z-50 mx-auto flex w-full flex-col gap-[10px]"
      style={{
        ...(expanded
          ? { top: expandedTopPadding }
          : { bottom: keyboard.layoutInset > 0 ? -keyboard.layoutInset : 0 }),
        maxWidth:
          "calc(448px + max(15px, var(--app-inset-left)) + max(15px, var(--app-inset-right)))",
        paddingLeft: "max(15px, var(--app-inset-left))",
        paddingRight: "max(15px, var(--app-inset-right))",
        paddingBottom: bottomPadding,
      }}
    >
      <motion.div
        layout={panelAnimateLayout && !expanded && !keyboardOpen}
        drag={swipeToClose ? "y" : false}
        dragConstraints={{ top: 0, bottom: 0 }}
        dragControls={dragControls}
        dragElastic={{ top: 0, bottom: 0.6 }}
        dragListener={swipeToClose && !bodyScrollable}
        dragMomentum={false}
        onDragEnd={(_, info) => {
          if (info.offset.y > 100 || info.velocity.y > 600) {
            onOpenChange(false);
          }
        }}
        className={cn(
          "relative flex w-full flex-col overflow-hidden rounded-[25px] bg-app-card",
          panelClassName,
        )}
        style={{
          height: expanded
            ? expandedHeight
            : panelHeight === "auto"
              ? undefined
              : panelHeight,
          maxHeight: expanded ? expandedHeight : panelMaxHeight,
        }}
      >
        <SheetHeader
          titleId={titleId}
          title={title}
          onBack={onBack}
          onClose={showCloseButton ? () => onOpenChange(false) : undefined}
          onPointerDown={
            swipeToClose && bodyScrollable
              ? handleHeaderPointerDown
              : undefined
          }
        />
        <motion.div
          ref={bodyRef}
          onBlur={handleBodyBlur}
          onFocus={handleBodyFocus}
          className={cn(
            "flex min-h-0 flex-auto flex-col overflow-y-auto overscroll-contain",
            bodyClassName,
          )}
          style={
            {
              "--sheet-footer-offset": expanded ? footerOffset : "0px",
            } as MotionStyle
          }
        >
          {children}
          {expanded ? <KeyboardSpacer offset={keyboardOffset} /> : null}
        </motion.div>
      </motion.div>
      {footer != null ? <div className="shrink-0">{footer}</div> : null}
    </Modal>
  );
}

export interface BottomSheetActionProps
  extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: "accent" | "destructive";
}

export function BottomSheetAction({
  className,
  type = "button",
  tone = "accent",
  ...props
}: BottomSheetActionProps): ReactElement {
  return (
    <button
      type={type}
      className={cn(
        "flex h-[50px] w-full items-center justify-center rounded-[25px] bg-app-card text-[15px] font-semibold transition-opacity active:opacity-70 disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent",
        tone === "destructive" ? "text-app-destructive" : "text-app-accent",
        className,
      )}
      {...props}
    />
  );
}

export function BottomSheetPrimaryAction({
  className,
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement>): ReactElement {
  return (
    <button
      type={type}
      className={cn(
        "flex h-[50px] w-full items-center justify-center rounded-[25px] bg-app-accent text-[15px] font-semibold text-white transition-opacity active:opacity-70 disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent",
        className,
      )}
      {...props}
    />
  );
}
