import { useParams } from "react-router";

import { TaskDetailScreen } from "~/components/tasks/detail/task-detail-screen";
import { parseOccurrenceTarget } from "~/lib/tasks/task-target";
import type { Route } from "./+types/task-occurrence-detail";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Задача — Milly" },
    { name: "description", content: "Детали задачи в Milly" },
  ];
}

export default function TaskOccurrenceDetail() {
  const { seriesId, occurrenceOn } = useParams<{
    seriesId: string;
    occurrenceOn: string;
  }>();

  return (
    <TaskDetailScreen
      mode="view"
      target={parseOccurrenceTarget(seriesId, occurrenceOn)}
    />
  );
}
