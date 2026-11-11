import { useRef } from "react";
import type { ReactElement } from "react";

import ellipsisIcon from "~/assets/icons/ellipsis.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import {
  getProjectCardSummary,
  getProjectProgressText,
} from "~/lib/projects/project-overview";
import { getProjectIcon } from "~/lib/projects/project-icons";
import type { ProjectResponse } from "~/lib/projects/types";

import { ProjectActionsMenu } from "./project-actions-menu";

export interface ProjectCardProps {
  project: ProjectResponse;
  menuMode: "active" | "archived";
  menuOpen: boolean;
  onOpenMenu: () => void;
  onCloseMenu: () => void;
  onEdit: () => void;
  onArchive: () => void;
  onUnarchive: () => void;
  onDelete: () => void;
}

export function ProjectCard({
  project,
  menuMode,
  menuOpen,
  onOpenMenu,
  onCloseMenu,
  onEdit,
  onArchive,
  onUnarchive,
  onDelete,
}: ProjectCardProps): ReactElement {
  const triggerRef = useRef<HTMLButtonElement>(null);
  const summary = getProjectCardSummary(project);

  return (
    <div className="relative flex min-h-[165px] flex-col gap-[11px] rounded-[25px] bg-app-card p-[15px]">
      <div className="flex items-center justify-between">
        <span style={{ color: project.color.hex }}>
          <AssetIcon
            className="size-[26px]"
            src={getProjectIcon(project.icon)}
          />
        </span>
        <button
          aria-expanded={menuOpen}
          aria-haspopup="menu"
          aria-label={`Действия с проектом «${project.name}»`}
          className="-m-[9px] p-[9px] text-app-text-secondary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
          onClick={() => {
            if (menuOpen) {
              onCloseMenu();
              triggerRef.current?.focus({ preventScroll: true });
              return;
            }

            onOpenMenu();
          }}
          ref={triggerRef}
          type="button"
        >
          <AssetIcon className="size-[18px]" src={ellipsisIcon} />
        </button>
      </div>
      <div className="flex min-w-0 flex-col gap-[3px]">
        <span className="min-w-0 truncate text-[15px] font-semibold leading-[18px] text-app-text">
          {project.name}
        </span>
        <span className="min-w-0 truncate text-[12px] leading-[1.4] text-app-text-secondary">
          {summary.subtitle}
        </span>
      </div>
      <div className="mt-auto flex flex-col gap-[3px]">
        <div
          aria-label={`Прогресс проекта «${project.name}»`}
          aria-valuemax={summary.progressMax}
          aria-valuemin={0}
          aria-valuenow={summary.progressValue}
          className="h-1 w-full overflow-hidden rounded-full bg-app-track"
          role="progressbar"
        >
          <div
            className="h-full rounded-full"
            style={{
              backgroundColor: project.color.hex,
              width: summary.progressWidth,
            }}
          />
        </div>
        <span className="text-[10px] leading-[1.4] text-app-text-secondary">
          {getProjectProgressText(project)}
        </span>
      </div>
      {menuOpen ? (
        <ProjectActionsMenu
          mode={menuMode}
          onArchive={onArchive}
          onClose={onCloseMenu}
          onDelete={onDelete}
          onEdit={onEdit}
          onUnarchive={onUnarchive}
          open
          triggerRef={triggerRef}
        />
      ) : null}
    </div>
  );
}
