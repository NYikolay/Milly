import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactElement, RefObject } from "react";
import { motion, useReducedMotion } from "motion/react";

import archiveIcon from "~/assets/icons/archive.svg?no-inline";
import editIcon from "~/assets/icons/edit.svg?no-inline";
import trashIcon from "~/assets/icons/trash.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import { cn } from "~/lib/cn";

import { getProjectMenuPosition } from "./project-menu-position";
import type { ProjectMenuPosition } from "./project-menu-position";

export interface ProjectActionsMenuProps {
  mode: "active" | "archived";
  open: boolean;
  triggerRef: RefObject<HTMLButtonElement | null>;
  onClose: () => void;
  onEdit: () => void;
  onArchive: () => void;
  onUnarchive: () => void;
  onDelete: () => void;
}

const MENU_ITEM_CLASSES =
  "flex h-5 w-full items-center gap-[5px] text-[13px] leading-[1.4] transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";
const MENU_ITEM_TEXT_CLASSES = cn(MENU_ITEM_CLASSES, "text-app-text");
const MENU_ITEM_DESTRUCTIVE_CLASSES = cn(
  MENU_ITEM_CLASSES,
  "text-app-destructive",
);

export function ProjectActionsMenu({
  mode,
  open,
  triggerRef,
  onClose,
  onEdit,
  onArchive,
  onUnarchive,
  onDelete,
}: ProjectActionsMenuProps): ReactElement | null {
  const menuRef = useRef<HTMLDivElement>(null);
  const firstItemRef = useRef<HTMLButtonElement>(null);
  const [position, setPosition] = useState<ProjectMenuPosition | null>(null);
  const reduceMotion = useReducedMotion();

  const close = useCallback(() => {
    onClose();
    triggerRef.current?.focus({ preventScroll: true });
  }, [onClose, triggerRef]);

  useEffect(() => {
    if (!open) {
      return;
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") {
        return;
      }

      event.preventDefault();
      close();
    }

    function handlePointerDown(event: PointerEvent) {
      const target = event.target;

      if (!(target instanceof Node)) {
        return;
      }

      if (
        menuRef.current?.contains(target) ||
        triggerRef.current?.contains(target)
      ) {
        return;
      }

      close();
    }

    function handleScroll(event: Event) {
      const target = event.target;

      if (target instanceof Node && menuRef.current?.contains(target)) {
        return;
      }

      close();
    }

    function handleResize() {
      close();
    }

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("pointerdown", handlePointerDown);
    window.addEventListener("scroll", handleScroll, true);
    window.addEventListener("resize", handleResize);

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("pointerdown", handlePointerDown);
      window.removeEventListener("scroll", handleScroll, true);
      window.removeEventListener("resize", handleResize);
    };
  }, [close, open, triggerRef]);

  useEffect(() => {
    if (!open) {
      setPosition(null);
      return;
    }

    const trigger = triggerRef.current;
    const menu = menuRef.current;

    if (!trigger || !menu) {
      return;
    }

    const triggerRect = trigger.getBoundingClientRect();
    const menuRect = menu.getBoundingClientRect();

    setPosition(
      getProjectMenuPosition(
        triggerRect,
        { width: window.innerWidth, height: window.innerHeight },
        { width: menuRect.width, height: menuRect.height },
      ),
    );
  }, [open, triggerRef]);

  useEffect(() => {
    if (!open || position === null) {
      return;
    }

    firstItemRef.current?.focus({ preventScroll: true });
  }, [open, position]);

  if (!open) {
    return null;
  }

  function runAction(action: () => void) {
    close();
    action();
  }

  return (
    <motion.div
      animate={{ opacity: 1, y: 0 }}
      aria-label="Действия с проектом"
      className="fixed z-50 flex w-[177px] flex-col gap-[12px] rounded-[25px] border border-app-stroke/50 bg-app-card/60 p-[15px] backdrop-blur-[48px]"
      initial={reduceMotion ? false : { opacity: 0, y: -4 }}
      ref={menuRef}
      role="menu"
      style={position ?? { visibility: "hidden" }}
      transition={{ duration: reduceMotion ? 0 : 0.15, ease: "easeOut" }}
    >
      <button
        className={MENU_ITEM_TEXT_CLASSES}
        onClick={() => runAction(onEdit)}
        ref={firstItemRef}
        role="menuitem"
        type="button"
      >
        <AssetIcon className="size-5" src={editIcon} />
        Редактировать
      </button>
      {mode === "active" ? (
        <button
          className={MENU_ITEM_TEXT_CLASSES}
          onClick={() => runAction(onArchive)}
          role="menuitem"
          type="button"
        >
          <AssetIcon className="size-5" src={archiveIcon} />
          Перенести в архив
        </button>
      ) : (
        <button
          className={MENU_ITEM_TEXT_CLASSES}
          onClick={() => runAction(onUnarchive)}
          role="menuitem"
          type="button"
        >
          <AssetIcon className="size-5" src={archiveIcon} />
          Восстановить
        </button>
      )}
      <button
        className={MENU_ITEM_DESTRUCTIVE_CLASSES}
        onClick={() => runAction(onDelete)}
        role="menuitem"
        type="button"
      >
        <AssetIcon className="size-5" src={trashIcon} />
        Удалить
      </button>
    </motion.div>
  );
}
