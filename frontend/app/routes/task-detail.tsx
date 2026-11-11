import { useParams } from "react-router";

import { TaskDetailScreen } from "~/components/tasks/detail/task-detail-screen";
import type { Route } from "./+types/task-detail";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Задача — Milly" },
    { name: "description", content: "Детали задачи в Milly" },
  ];
}

export default function TaskDetail() {
  const { id } = useParams<{ id: string }>();
  const parsedId = Number(id);
  const isValidId = Number.isSafeInteger(parsedId) && parsedId > 0;

  return (
    <TaskDetailScreen
      isValidId={isValidId}
      mode="view"
      taskId={isValidId ? parsedId : 0}
    />
  );
}
