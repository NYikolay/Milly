import { useParams } from "react-router";

import { parseOccurrenceTarget } from "~/lib/tasks/task-target";
import type { Route } from "./+types/task-occurrence-priority";
import { TaskPriorityScreen } from "./task-priority";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Приоритет — Milly" },
    { name: "description", content: "Изменение приоритета задачи в Milly" },
  ];
}

export default function TaskOccurrencePriority() {
  const { seriesId, occurrenceOn } = useParams<{
    seriesId: string;
    occurrenceOn: string;
  }>();

  return (
    <TaskPriorityScreen
      target={parseOccurrenceTarget(seriesId, occurrenceOn)}
    />
  );
}
