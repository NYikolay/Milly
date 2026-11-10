import type { ReactElement } from "react";

import { TaskSegments } from "~/components/tasks/task-segments";
import type { TaskSegmentId } from "~/components/tasks/task-segments";

import { ProjectCreateForm } from "./project-create-form";
import type { ProjectCreateFormProps } from "./project-create-form";

export interface ProjectCreateViewProps extends ProjectCreateFormProps {
  onSelectSegment: (id: TaskSegmentId) => void;
}

export function ProjectCreateView({
  onSelectSegment,
  ...formProps
}: ProjectCreateViewProps): ReactElement {
  return (
    <div className="flex flex-1 flex-col gap-2">
      <h1 className="sr-only">Создание проекта</h1>
      <div className="pb-[15px] pt-[15px]">
        <TaskSegments onSelect={onSelectSegment} value="projects" />
      </div>
      <ProjectCreateForm {...formProps} />
    </div>
  );
}
