import { useParams } from "react-router";

import { parseOccurrenceTarget } from "~/lib/tasks/task-target";
import type { Route } from "./+types/task-occurrence-project";
import { TaskProjectScreen } from "./task-project";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Проект — Milly" },
    { name: "description", content: "Изменение проекта задачи в Milly" },
  ];
}

export default function TaskOccurrenceProject() {
  const { seriesId, occurrenceOn } = useParams<{
    seriesId: string;
    occurrenceOn: string;
  }>();

  return (
    <TaskProjectScreen target={parseOccurrenceTarget(seriesId, occurrenceOn)} />
  );
}
