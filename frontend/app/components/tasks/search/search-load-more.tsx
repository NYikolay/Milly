import type { ReactElement } from "react";

import { TaskRowsSkeleton } from "~/components/tasks/task-rows-skeleton";

export interface SearchLoadMoreProps {
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  isFetchNextPageError: boolean;
  onRetry: () => void;
}

export function SearchLoadMore({
  hasNextPage,
  isFetchingNextPage,
  isFetchNextPageError,
  onRetry,
}: SearchLoadMoreProps): ReactElement | null {
  if (!hasNextPage) {
    return null;
  }

  if (isFetchingNextPage) {
    return <TaskRowsSkeleton rows={2} />;
  }

  if (isFetchNextPageError) {
    return (
      <div
        className="flex flex-col gap-[10px] rounded-[20px] bg-app-card p-[15px]"
        role="alert"
      >
        <p className="text-[15px] font-semibold leading-[1.4] text-app-text">
          Не удалось загрузить ещё задачи
        </p>
        <button
          className="self-start text-[15px] font-semibold text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
          onClick={onRetry}
          type="button"
        >
          Повторить
        </button>
      </div>
    );
  }

  return null;
}
