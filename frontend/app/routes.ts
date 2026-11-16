import {
  type RouteConfig,
  index,
  layout,
  route,
} from "@react-router/dev/routes";

export default [
  layout("routes/_app.tsx", [
    index("routes/home.tsx"),
    route("tasks", "routes/tasks.tsx"),
    route("tasks/search", "routes/task-search.tsx"),
    route("tasks/projects", "routes/task-projects.tsx"),
    route("tasks/projects/new", "routes/task-project-create.tsx"),
    route("tasks/projects/archive", "routes/task-projects-archive.tsx"),
    route("tasks/projects/:id/edit", "routes/task-project-edit.tsx"),
    route(
      "tasks/series/:seriesId/occurrences/:occurrenceOn",
      "routes/task-occurrence-detail.tsx",
    ),
    route(
      "tasks/series/:seriesId/occurrences/:occurrenceOn/edit",
      "routes/task-occurrence-edit.tsx",
    ),
    route(
      "tasks/series/:seriesId/occurrences/:occurrenceOn/reminders",
      "routes/task-occurrence-reminders.tsx",
    ),
    route(
      "tasks/series/:seriesId/occurrences/:occurrenceOn/priority",
      "routes/task-occurrence-priority.tsx",
    ),
    route(
      "tasks/series/:seriesId/occurrences/:occurrenceOn/project",
      "routes/task-occurrence-project.tsx",
    ),
    route(
      "tasks/series/:seriesId/occurrences/:occurrenceOn/labels",
      "routes/task-occurrence-labels.tsx",
    ),
    route("tasks/:id/edit", "routes/task-edit.tsx"),
    route("tasks/:id", "routes/task-detail.tsx"),
    route("tasks/:id/reminders", "routes/task-reminders.tsx"),
    route("tasks/:id/priority", "routes/task-priority.tsx"),
    route("tasks/:id/project", "routes/task-project.tsx"),
    route("tasks/:id/labels", "routes/task-labels.tsx"),
  ]),
] satisfies RouteConfig;
