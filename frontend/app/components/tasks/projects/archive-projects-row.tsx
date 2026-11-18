import type { ReactElement } from "react";
import { Link } from "react-router";

import archiveIcon from "~/assets/icons/archive.svg?no-inline";
import chevronRightIcon from "~/assets/icons/chevron-right.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import { PROJECTS_ARCHIVE_TITLE } from "~/lib/projects/project-copy";

export interface ArchiveProjectsRowProps {
  count: number;
  onOpen: () => void;
}

export function ArchiveProjectsRow({
  count,
  onOpen,
}: ArchiveProjectsRowProps): ReactElement {
  return (
    <Link
      className="flex h-[50px] w-full items-center gap-3 rounded-[25px] bg-app-card px-4 transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
      onClick={onOpen}
      to="/tasks/projects/archive"
    >
      <AssetIcon
        className="size-[21px] text-app-text-secondary"
        src={archiveIcon}
      />
      <span className="flex-1 text-[16px] leading-[21px] text-app-text">
        {PROJECTS_ARCHIVE_TITLE}
      </span>
      <span className="text-[13px] leading-[1.4] text-app-text-secondary">
        {count}
      </span>
      <AssetIcon className="size-[18px] text-app-text-secondary" src={chevronRightIcon} />
    </Link>
  );
}
