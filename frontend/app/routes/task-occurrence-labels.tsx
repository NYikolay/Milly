import { useParams } from "react-router";

import { parseOccurrenceTarget } from "~/lib/tasks/task-target";
import type { Route } from "./+types/task-occurrence-labels";
import { TaskLabelsScreen } from "./task-labels";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Метки — Milly" },
    { name: "description", content: "Изменение меток задачи в Milly" },
  ];
}

export default function TaskOccurrenceLabels() {
  const { seriesId, occurrenceOn } = useParams<{
    seriesId: string;
    occurrenceOn: string;
  }>();

  return (
    <TaskLabelsScreen target={parseOccurrenceTarget(seriesId, occurrenceOn)} />
  );
}
