import type { ReactElement } from "react";

export interface ProjectsSectionHeaderProps {
  title: string;
  showAllCount?: number;
  onShowAll?: () => void;
}

export function ProjectsSectionHeader({
  title,
  showAllCount,
  onShowAll,
}: ProjectsSectionHeaderProps): ReactElement {
  const showAll =
    showAllCount !== undefined && onShowAll !== undefined ? onShowAll : null;

  return (
    <div className="flex items-center justify-between gap-[5px] px-[15px]">
      <h2 className="text-[16px] font-semibold leading-[19px] text-app-text-secondary">
        {title}
      </h2>
      {showAll !== null ? (
        <button
          aria-label={`Посмотреть все проекты: ${showAllCount}`}
          className="text-[13px] leading-[1.4] text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
          onClick={showAll}
          type="button"
        >
          Посмотреть все ({showAllCount})
        </button>
      ) : null}
    </div>
  );
}
