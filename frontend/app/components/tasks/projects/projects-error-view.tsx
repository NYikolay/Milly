import type { ReactElement } from "react";

import { TaskSegments } from "~/components/tasks/task-segments";
import type { TaskSegmentId } from "~/components/tasks/task-segments";
import {
  PROJECTS_SUBTITLE,
  PROJECTS_TITLE,
} from "~/lib/projects/project-copy";

export interface ProjectsErrorViewProps {
  variant: "list" | "archive";
  onRetry: () => void;
  onSelectSegment: (id: TaskSegmentId) => void;
}

const COPY = {
  list: {
    title: PROJECTS_TITLE,
    subtitle: PROJECTS_SUBTITLE,
  },
  archive: {
    title: "Архив проектов",
    subtitle:
      "Тут хранятся архивы ваших проектов, при необходимости вы можете их восстановить.",
  },
} as const;

export function ProjectsErrorView({
  variant,
  onRetry,
  onSelectSegment,
}: ProjectsErrorViewProps): ReactElement {
  const copy = COPY[variant];

  return (
    <div className="flex flex-1 flex-col gap-2">
      <div className="pb-[15px] pt-[15px]">
        <TaskSegments onSelect={onSelectSegment} value="projects" />
      </div>
      <div className="flex flex-col gap-2">
        <div className="flex flex-col gap-[5px] px-[15px]">
          <h1 className="break-words text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-text">
            {copy.title}
          </h1>
          <p className="text-[13px] leading-[1.4] text-app-text-secondary">
            {copy.subtitle}
          </p>
        </div>
        <div
          className="flex flex-col gap-[10px] rounded-[25px] bg-app-card p-[15px]"
          role="alert"
        >
          <p className="text-[17px] font-semibold leading-[1.3] text-app-text">
            Не удалось загрузить проекты
          </p>
          <button
            className="self-start text-[15px] font-semibold text-app-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
            onClick={onRetry}
            type="button"
          >
            Повторить
          </button>
        </div>
      </div>
    </div>
  );
}
