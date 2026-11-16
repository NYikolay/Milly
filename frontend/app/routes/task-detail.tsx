import { useParams } from "react-router";

import { TaskDetailScreen } from "~/components/tasks/detail/task-detail-screen";
import { parseTaskIdTarget } from "~/lib/tasks/task-target";
import type { Route } from "./+types/task-detail";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Задача — Milly" },
    { name: "description", content: "Детали задачи в Milly" },
  ];
}

export default function TaskDetail() {
  const { id } = useParams<{ id: string }>();

  return (
    <TaskDetailScreen
      mode="view"
      target={parseTaskIdTarget(id)}
    />
  );
}
