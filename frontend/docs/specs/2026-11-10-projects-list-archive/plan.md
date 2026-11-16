# «Список проектов» и «Архив проектов» — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:test-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Реализовать `/tasks/projects` и `/tasks/projects/archive` по 12 фреймам Figma: статистику, сетку карточек с прогрессом, поповер действий, архивацию/восстановление, подтверждение удаления, пустые/загрузочные/ошибочные состояния, light/dark и Telegram BackButton. Создание и редактирование проекта остаются неактивными до отдельных фреймов.

**Architecture:** Оба экрана открываются из сегмента «Проекты» и читают один запрос `GET /projects?limit=100&include_archived=true` с ключом `["projects","overview"]`. Чистый `buildProjectOverview` делит проекты на активные/архивные и считает статистику; `getProjectCardSummary` формирует подпись и ширину прогресса. Мутации `useArchiveProject`/`useUnarchiveProject`/`useDeleteProject` оптимистично меняют кэш `["projects","overview"]`, откатываются при ошибке и инвалидируют `["projects"]`, `["tasks"]`, `["task-series"]`. Презентационные компоненты `ProjectStatsCard`, `ProjectCard`, `ProjectActionsMenu`, `DeleteProjectModal`, `ProjectsView`, `ArchiveProjectsView` рендерят фреймы; route-модули оркестрируют данные, меню, мутации и навигацию.

**Tech Stack:** React Router 8 Framework Mode (SSR), React 19, TypeScript 5.9 strict, Tailwind CSS 4, TanStack React Query 5, Vitest 5 (node, `renderToStaticMarkup`), sonner, motion (существующий `Modal`).

**Spec:** `docs/specs/2026-11-10-projects-list-archive/spec.md`

## Global Constraints

- Только токены `app-*`; light/dark через `data-app-theme`, без `dark:` и хардкода цветов. Исключения — inline `color`/`backgroundColor` из `project.color.hex` для иконки и прогресса карточки.
- SSR включён; защищённые данные проектов не попадают в SSR-ответ; `useQuery` только после `AuthGate`.
- Новые зависимости не добавляются; иконки — локальные SVG assets.
- Все API-запросы — через `apiRequest`; `fetch` в компонентах не используется.
- Ключ обзора — строго `["projects","overview"]`; существующий `["projects"]` не менять. Все инвалидации проектов идут префиксом `["projects"]`.
- `GET /projects?limit=100&include_archived=true`; пагинация сверх 100 — вне scope.
- TypeScript strict, без `any`; типы — через `import type`; алиас `~/*`.
- Файлы — `kebab-case`, компоненты — `PascalCase`; `default export` только у route-модулей.
- Тесты — Vitest, `app/**/*.test.ts`, среда `node`, без jsdom/Testing Library. Компоненты — через `renderToStaticMarkup`, мутации — через фабрики опций с реальным `QueryClient`.
- Линтера нет; `npm run lint` не добавлять.
- Тексты: «Проекты», «Важное - по своим местам», «Архив проектов», «Тут хранятся архивы ваших проектов, при необходимости вы можете их восстановить.», «Мои проекты», «Проекты», «Создать проект», «Разделяйте большие планы на маленькие шаги.», «Действующие проекты отсутствуют», «Архив проектов пуст», «Задач нет», «Все задачи выполнены», `${remaining} … осталось`, «X из Y выполнено», «Посмотреть все (N)», «Редактировать», «Перенести в архив», «Восстановить из архива», «Удалить», «Удалить проект», «Отмена», «Вы точно хотите удалить проект {name}?», «Все задачи проекта также будут удалены», «Не удалось загрузить проекты», «Не удалось обновить проекты», «Повторить», «Проект перенесён в архив», «Проект восстановлен», «Проект удалён».
- «Создать проект» и «Редактировать» — `aria-disabled="true"`, без обработчиков.
- На обоих экранах нижняя навигация активна `tasks`, FAB отсутствует.
- Ширины `320 / 412 / 448px`, light/dark и safe-area не ломаются.
- Не коммитить, не менять git-историю и не создавать ветки без отдельного запроса.
- Все проверки: `npm test`, `npm run typecheck`, `npm run build`.

## Review Focus

- Статистика списка — `activeCount` и сумма `remaining`; статистика архива — `activeCount` и сумма `completed`; пустой архив без статистики, пустой список с `0 / 0`.
- Порядок блоков: непустой список — статистика → создание → подсказка → архив → секция; пустой список — статистика → секция с пустой карточкой → архив → создание → подсказка.
- При `active.length > 4` видны первые 4 карточки и «Посмотреть все (N)»; раскрытие на месте, ссылка исчезает; архив показывает все архивные карточки.
- Карточка: иконка цвета проекта, подпись по `progress`, прогресс цвета проекта, `4px` при `total === 0`, `role="progressbar"`.
- Меню: поповер у «⋯», один открытый, закрытие по клику вне/Escape/скроллу, «Редактировать» disabled, архивный режим с «Восстановить из архива».
- Архивация/восстановление: оптимистичное перемещение, откат при ошибке, `404` как успех, haptics/toast, инвалидации `["projects"]`, `["tasks"]`, `["task-series"]`.
- Удаление: подтверждение с именем и предупреждением, pending блокирует закрытие, `404` как успех, прочая ошибка остаётся в модалке.
- Архив: BackButton с fallback `/tasks/projects`; после удаления последнего проекта — пустое состояние без статистики.
- RouteSkeleton не должен отдавать `TaskDetailSkeleton` на `/tasks/projects*`.
- SSR не содержит данных проектов; meta обоих маршрутов корректна.

## File Structure

- `app/lib/projects/` — доменный слой: `projects-api.ts` (запросы),
  `projects-query.ts` (ключи/опции), `project-overview.ts` (split, stats,
  summary, оптимистичные помощники), `project-toasts.ts`, `project-copy.ts`,
  `project-icons.ts`.
- `app/hooks/` — мутации: `use-archive-project.ts` (архив и восстановление),
  `use-delete-project.ts`.
- `app/components/tasks/projects/` — презентационный слой: `projects-view`,
  `archive-projects-view`, `project-card`, `project-actions-menu`,
  `project-menu-position`, `project-stats-card`, `delete-project-modal`,
  `create-project-button`, `archive-projects-row`, `empty-projects-card`,
  `projects-section-header`, `projects-page-skeleton`,
  `archive-projects-skeleton`, `projects-error-view`, `projects-inline-error`.
- `app/routes/` — `task-projects.tsx`, `task-projects-archive.tsx`.
- `app/components/layout/route-skeleton.tsx`,
  `app/components/tasks/task-segments.tsx`,
  `app/hooks/use-task-segment-navigation.ts` — интеграция навигации.
- `docs/agents/` + `AGENTS.md` — документация и QA.

---

## Pre-flight

- [ ] **Step 1: Зафиксировать baseline**

Run: `npm test`
Expected: PASS. Если есть предсуществующие падения, остановиться, зафиксировать их и не приписывать этому плану.

- [ ] **Step 2: Проверить отсутствие конфликтов файлов**

Убедиться, что `app/routes/task-projects.tsx`, `app/routes/task-projects-archive.tsx`,
`app/components/tasks/projects/`, `app/hooks/use-archive-project.ts`,
`app/hooks/use-delete-project.ts` и
`app/lib/projects/project-overview.ts` ещё не существуют.

---

### Task 1: Данные, обзор и тосты

**Files:**
- Modify: `app/lib/projects/projects-api.ts`
- Modify: `app/lib/projects/projects-query.ts`
- Create: `app/lib/projects/project-overview.ts`
- Create: `app/lib/projects/project-toasts.ts`
- Test: `app/lib/projects/projects-api.test.ts`
- Test: `app/lib/projects/projects-query.test.ts`
- Test: `app/lib/projects/project-overview.test.ts`
- Test: `app/lib/projects/project-toasts.test.ts`

**Interfaces:**
- Produces:
  - `export async function fetchProjectOverview(signal?: AbortSignal): Promise<ProjectResponse[]>`
  - `export function archiveProject(projectId: number, signal?: AbortSignal): Promise<ProjectResponse>`
  - `export function unarchiveProject(projectId: number, signal?: AbortSignal): Promise<ProjectResponse>`
  - `export function deleteProject(projectId: number, signal?: AbortSignal): Promise<void>`
  - `export const PROJECT_OVERVIEW_QUERY_KEY = ["projects", "overview"] as const`
  - `export const projectsOverviewQueryOptions`
  - `export interface ProjectOverviewStats { activeCount: number; plannedTasks: number; completedTasks: number }`
  - `export interface ProjectOverview { active: ProjectResponse[]; archived: ProjectResponse[]; stats: ProjectOverviewStats }`
  - `export interface ProjectCardSummary { subtitle: string; progressWidth: string; progressValue: number; progressMax: number }`
  - `export function buildProjectOverview(projects: readonly ProjectResponse[]): ProjectOverview`
  - `export function getProjectCardSummary(project: ProjectResponse): ProjectCardSummary`
  - `export function getProjectProgressText(project: ProjectResponse): string`
  - `export function applyProjectArchived(projects: ProjectResponse[], projectId: number, archivedAt: string | null): ProjectResponse[]`
  - `export function removeProject(projects: ProjectResponse[], projectId: number): ProjectResponse[]`
  - `export const PROJECT_ARCHIVED_TOAST_MESSAGE = "Проект перенесён в архив"`
  - `export const PROJECT_UNARCHIVED_TOAST_MESSAGE = "Проект восстановлен"`
  - `export const PROJECT_DELETED_TOAST_MESSAGE = "Проект удалён"`
  - `export const PROJECT_ARCHIVE_ERROR = "Не удалось перенести проект в архив. Попробуйте ещё раз."`
  - `export const PROJECT_UNARCHIVE_ERROR = "Не удалось восстановить проект. Попробуйте ещё раз."`
  - `export const PROJECT_DELETE_ERROR = "Не удалось удалить проект. Попробуйте ещё раз."`
  - `export function showProjectArchivedToast(): void`
  - `export function showProjectUnarchivedToast(): void`
  - `export function showProjectDeletedToast(): void`
  - `export function showProjectArchiveErrorToast(): void`
  - `export function showProjectUnarchiveErrorToast(): void`
- Consumes: `apiRequest`, `pluralizeRu`, `ProjectResponse`.

- [ ] **Step 1: Написать падающие тесты API**

В `app/lib/projects/projects-api.test.ts` добавить импорты
`fetchProjectOverview`, `archiveProject`, `unarchiveProject`, `deleteProject`
и тесты:

```ts
it("fetches active and archived projects for the overview", async () => {
  apiRequestMock.mockResolvedValue({ items: [project], next_cursor: null });

  await expect(fetchProjectOverview()).resolves.toEqual([project]);
  expect(apiRequestMock).toHaveBeenCalledWith(
    "/projects?limit=100&include_archived=true",
    { signal: undefined },
  );
});

it("archives a project with POST", async () => {
  apiRequestMock.mockResolvedValue(project({ archived_at: "2026-11-10T10:00:00.000Z" }));

  await archiveProject(10);

  expect(apiRequestMock).toHaveBeenCalledWith("/projects/10/archive", {
    method: "POST",
    signal: undefined,
  });
});

it("unarchives a project with POST", async () => {
  apiRequestMock.mockResolvedValue(project({ archived_at: null }));

  await unarchiveProject(10);

  expect(apiRequestMock).toHaveBeenCalledWith("/projects/10/unarchive", {
    method: "POST",
    signal: undefined,
  });
});

it("deletes a project with DELETE", async () => {
  apiRequestMock.mockResolvedValue(undefined);

  await expect(deleteProject(10)).resolves.toBeUndefined();
  expect(apiRequestMock).toHaveBeenCalledWith("/projects/10", {
    method: "DELETE",
    signal: undefined,
  });
});
```

- [ ] **Step 2: Написать падающие тесты ключа обзора**

В `app/lib/projects/projects-query.test.ts` добавить:

```ts
it("uses the overview key and fetcher", async () => {
  expect(PROJECT_OVERVIEW_QUERY_KEY).toEqual(["projects", "overview"]);
  expect(projectsOverviewQueryOptions.queryKey).toEqual(
    PROJECT_OVERVIEW_QUERY_KEY,
  );
  await expect(
    (projectsOverviewQueryOptions.queryFn as () => Promise<unknown>)(),
  ).resolves.toEqual([project]);
});
```

Мокнуть `fetchProjectOverview` через `vi.mock("./projects-api", ...)`.

- [ ] **Step 3: Написать падающие тесты обзора**

Создать `app/lib/projects/project-overview.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import type { ProjectResponse } from "./types";
import {
  applyProjectArchived,
  buildProjectOverview,
  getProjectCardSummary,
  getProjectProgressText,
  removeProject,
} from "./project-overview";

function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 1,
    name: "Дом",
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Синий", hex: "#007AFF" },
    progress: { total: 10, completed: 4, remaining: 6 },
    archived_at: null,
    created_at: "2026-11-01T10:00:00.000Z",
    updated_at: "2026-11-01T10:00:00.000Z",
    ...overrides,
  };
}

describe("buildProjectOverview", () => {
  it("splits active and archived projects and sums progress", () => {
    const overview = buildProjectOverview([
      project({ id: 1, name: "Дом" }),
      project({
        id: 2,
        name: "Личное",
        progress: { total: 8, completed: 3, remaining: 5 },
      }),
      project({
        id: 3,
        name: "Старое",
        archived_at: "2026-10-01T10:00:00.000Z",
        progress: { total: 20, completed: 20, remaining: 0 },
      }),
    ]);

    expect(overview.active.map((item) => item.id)).toEqual([1, 2]);
    expect(overview.archived.map((item) => item.id)).toEqual([3]);
    expect(overview.stats).toEqual({
      activeCount: 2,
      plannedTasks: 11,
      completedTasks: 20,
    });
  });

  it("returns zero stats for an empty list", () => {
    expect(buildProjectOverview([]).stats).toEqual({
      activeCount: 0,
      plannedTasks: 0,
      completedTasks: 0,
    });
  });
});

describe("getProjectCardSummary", () => {
  it("describes an empty project with a 4px marker", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 0, completed: 0, remaining: 0 } }),
      ),
    ).toEqual({
      subtitle: "Задач нет",
      progressWidth: "4px",
      progressValue: 0,
      progressMax: 1,
    });
  });

  it("describes a completed project with 100%", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 10, completed: 10, remaining: 0 } }),
      ),
    ).toEqual({
      subtitle: "Все задачи выполнены",
      progressWidth: "100%",
      progressValue: 10,
      progressMax: 10,
    });
  });

  it("pluralizes the remaining tasks and clamps the width", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 10, completed: 4, remaining: 6 } }),
      ),
    ).toMatchObject({
      subtitle: "6 задач осталось",
      progressWidth: "40%",
      progressValue: 4,
      progressMax: 10,
    });
  });

  it("clamps a completed value larger than total", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 10, completed: 12, remaining: 0 } }),
      ),
    ).toEqual({
      subtitle: "Все задачи выполнены",
      progressWidth: "100%",
      progressValue: 10,
      progressMax: 10,
    });
  });

  it("uses the singular form for one task", () => {
    expect(
      getProjectCardSummary(
        project({ progress: { total: 2, completed: 1, remaining: 1 } }),
      ).subtitle,
    ).toBe("1 задача осталось");
  });

  it("formats the progress text", () => {
    expect(getProjectProgressText(project())).toBe("4 из 10 выполнено");
  });
});

describe("applyProjectArchived", () => {
  it("sets archived_at without mutating the input", () => {
    const current = [project({ id: 1 }), project({ id: 2 })];
    const next = applyProjectArchived(current, 1, "2026-11-10T10:00:00.000Z");

    expect(next[0].archived_at).toBe("2026-11-10T10:00:00.000Z");
    expect(current[0].archived_at).toBeNull();
  });

  it("returns the same array for an unknown project", () => {
    const current = [project({ id: 1 })];
    expect(applyProjectArchived(current, 99, null)).toBe(current);
  });
});

describe("removeProject", () => {
  it("filters the project out", () => {
    expect(removeProject([project({ id: 1 }), project({ id: 2 })], 1)).toEqual([
      expect.objectContaining({ id: 2 }),
    ]);
  });

  it("returns the same array for an unknown project", () => {
    const current = [project({ id: 1 })];
    expect(removeProject(current, 99)).toBe(current);
  });
});
```

- [ ] **Step 4: Написать падающие тесты тостов**

Создать `app/lib/projects/project-toasts.test.ts` по образцу
`app/lib/tasks/task-toasts.test.ts`: мокнуть `sonner`, проверить
`toast.success` для архива/восстановления/удаления и `toast.error(..., { icon: null })`
для ошибок архива/восстановления.

- [ ] **Step 5: Запустить тесты и убедиться, что они падают**

Run:
```bash
npx vitest run app/lib/projects/projects-api.test.ts app/lib/projects/projects-query.test.ts app/lib/projects/project-overview.test.ts app/lib/projects/project-toasts.test.ts
```
Expected: FAIL — новые экспорты отсутствуют.

- [ ] **Step 6: Реализовать API**

`app/lib/projects/projects-api.ts` — добавить:

```ts
export async function fetchProjectOverview(
  signal?: AbortSignal,
): Promise<ProjectResponse[]> {
  const response = await apiRequest<ProjectsListResponse>(
    "/projects?limit=100&include_archived=true",
    { signal },
  );

  return response.items;
}

export function archiveProject(
  projectId: number,
  signal?: AbortSignal,
): Promise<ProjectResponse> {
  return apiRequest<ProjectResponse>(`/projects/${projectId}/archive`, {
    method: "POST",
    signal,
  });
}

export function unarchiveProject(
  projectId: number,
  signal?: AbortSignal,
): Promise<ProjectResponse> {
  return apiRequest<ProjectResponse>(`/projects/${projectId}/unarchive`, {
    method: "POST",
    signal,
  });
}

export function deleteProject(
  projectId: number,
  signal?: AbortSignal,
): Promise<void> {
  return apiRequest<void>(`/projects/${projectId}`, {
    method: "DELETE",
    signal,
  });
}
```

- [ ] **Step 7: Реализовать query options**

`app/lib/projects/projects-query.ts` — добавить:

```ts
export const PROJECT_OVERVIEW_QUERY_KEY = ["projects", "overview"] as const;

export const projectsOverviewQueryOptions = queryOptions({
  queryKey: PROJECT_OVERVIEW_QUERY_KEY,
  queryFn: ({ signal }) => fetchProjectOverview(signal),
});
```

- [ ] **Step 8: Реализовать обзор**

Создать `app/lib/projects/project-overview.ts`:

```ts
import { pluralizeRu } from "~/lib/tasks/pluralize";

import type { ProjectResponse } from "./types";

export interface ProjectOverviewStats {
  activeCount: number;
  plannedTasks: number;
  completedTasks: number;
}

export interface ProjectOverview {
  active: ProjectResponse[];
  archived: ProjectResponse[];
  stats: ProjectOverviewStats;
}

export interface ProjectCardSummary {
  subtitle: string;
  progressWidth: string;
  progressValue: number;
  progressMax: number;
}

export function buildProjectOverview(
  projects: readonly ProjectResponse[],
): ProjectOverview {
  const active = projects.filter((project) => project.archived_at === null);
  const archived = projects.filter((project) => project.archived_at !== null);

  return {
    active,
    archived,
    stats: {
      activeCount: active.length,
      plannedTasks: active.reduce(
        (total, project) => total + project.progress.remaining,
        0,
      ),
      completedTasks: archived.reduce(
        (total, project) => total + project.progress.completed,
        0,
      ),
    },
  };
}

export function getProjectCardSummary(
  project: ProjectResponse,
): ProjectCardSummary {
  const { total, completed, remaining } = project.progress;

  if (total === 0) {
    return {
      subtitle: "Задач нет",
      progressWidth: "4px",
      progressValue: 0,
      progressMax: 1,
    };
  }

  const percent = Math.min(
    100,
    Math.max(0, Math.round((completed / total) * 100)),
  );
  const progressValue = Math.min(total, Math.max(0, completed));

  return {
    subtitle:
      remaining === 0
        ? "Все задачи выполнены"
        : `${remaining} ${pluralizeRu(remaining, "задача", "задачи", "задач")} осталось`,
    progressWidth: `${percent}%`,
    progressValue,
    progressMax: total,
  };
}

export function getProjectProgressText(project: ProjectResponse): string {
  return `${project.progress.completed} из ${project.progress.total} выполнено`;
}

export function applyProjectArchived(
  projects: ProjectResponse[],
  projectId: number,
  archivedAt: string | null,
): ProjectResponse[] {
  if (!projects.some((project) => project.id === projectId)) {
    return projects;
  }

  return projects.map((project) =>
    project.id === projectId ? { ...project, archived_at: archivedAt } : project,
  );
}

export function removeProject(
  projects: ProjectResponse[],
  projectId: number,
): ProjectResponse[] {
  if (!projects.some((project) => project.id === projectId)) {
    return projects;
  }

  return projects.filter((project) => project.id !== projectId);
}
```

- [ ] **Step 9: Реализовать тосты**

Создать `app/lib/projects/project-toasts.ts` по образцу
`app/lib/tasks/task-toasts.ts`; success-тосты без иконки, error-тосты —
`toast.error(..., { icon: null })`.

- [ ] **Step 10: Запустить тесты**

Run:
```bash
npx vitest run app/lib/projects
```
Expected: PASS.

---

### Task 2: Мутации архивации, восстановления и удаления

**Files:**
- Create: `app/hooks/use-archive-project.ts`
- Create: `app/hooks/use-delete-project.ts`
- Test: `app/hooks/use-archive-project.test.ts`
- Test: `app/hooks/use-delete-project.test.ts`

**Interfaces:**
- Produces:
  - `export interface ProjectArchiveMutationContext { previous: ProjectResponse[] | undefined }`
  - `export interface ProjectArchiveMutationOptions { mutationFn: (projectId: number) => Promise<ProjectResponse>; onMutate: (projectId: number) => Promise<ProjectArchiveMutationContext>; onError: (error: Error, projectId: number, context: ProjectArchiveMutationContext | undefined) => void; onSuccess: (project: ProjectResponse) => void; onSettled: () => void }`
  - `export function createArchiveProjectMutationOptions({ queryClient, haptics }: { queryClient: QueryClient; haptics: TelegramHaptics }): ProjectArchiveMutationOptions`
  - `export function createUnarchiveProjectMutationOptions({ queryClient, haptics }: { queryClient: QueryClient; haptics: TelegramHaptics }): ProjectArchiveMutationOptions`
  - `export function useArchiveProject(): UseMutationResult<ProjectResponse, Error, number>`
  - `export function useUnarchiveProject(): UseMutationResult<ProjectResponse, Error, number>`
  - `export interface DeleteProjectMutationContext { previous: ProjectResponse[] | undefined }`
  - `export interface DeleteProjectMutationOptions { mutationFn: (projectId: number) => Promise<void>; onMutate: (projectId: number) => Promise<DeleteProjectMutationContext>; onError: (error: Error, projectId: number, context: DeleteProjectMutationContext | undefined) => void; onSuccess: () => void; onSettled: () => void }`
  - `export function createDeleteProjectMutationOptions({ queryClient, haptics, onDeleted }: { queryClient: QueryClient; haptics: TelegramHaptics; onDeleted: () => void }): DeleteProjectMutationOptions`
  - `export function useDeleteProject(onDeleted: () => void): UseMutationResult<void, Error, number>`
- Consumes: `PROJECT_OVERVIEW_QUERY_KEY`, `PROJECTS_QUERY_KEY`, `applyProjectArchived`, `removeProject`, `archiveProject`, `unarchiveProject`, `deleteProject`, project toasts, `ApiError`, `TelegramHaptics`.

- [ ] **Step 1: Написать падающие тесты архивации**

Создать `app/hooks/use-archive-project.test.ts` по образцу
`app/hooks/use-update-task-project.test.ts`:

```ts
import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "~/lib/api/errors";
import { archiveProject, unarchiveProject } from "~/lib/projects/projects-api";
import { PROJECT_OVERVIEW_QUERY_KEY } from "~/lib/projects/projects-query";
import {
  showProjectArchivedToast,
  showProjectArchiveErrorToast,
  showProjectUnarchivedToast,
  showProjectUnarchiveErrorToast,
} from "~/lib/projects/project-toasts";
import type { ProjectResponse } from "~/lib/projects/types";
import type { TelegramHaptics } from "~/providers/telegram-provider";

import {
  createArchiveProjectMutationOptions,
  createUnarchiveProjectMutationOptions,
} from "./use-archive-project";

vi.mock("~/lib/projects/projects-api", () => ({
  archiveProject: vi.fn(),
  unarchiveProject: vi.fn(),
}));
vi.mock("~/lib/projects/project-toasts", () => ({
  showProjectArchivedToast: vi.fn(),
  showProjectArchiveErrorToast: vi.fn(),
  showProjectUnarchivedToast: vi.fn(),
  showProjectUnarchiveErrorToast: vi.fn(),
}));
```

Проверить:

- `archiveProject` вызывается с `10`;
- `onMutate(10)` ставит `archived_at` и возвращает снимок;
- ошибка `500` откатывает снимок, вызывает `notification("error")` и
  `showProjectArchiveErrorToast()`;
- ошибка `404` не откатывает снимок, не вызывает error toast, инвалидирует
  `["projects"]`;
- успех заменяет проект ответом backend, вызывает
  `notification("success")` и `showProjectArchivedToast()`;
- `onSettled` инвалидирует `["projects"]`, `["tasks"]`, `["task-series"]`;
- unarchive-фабрика ставит `archived_at: null`, использует
  `unarchiveProject`, success/error тосты восстановления.

- [ ] **Step 2: Написать падающие тесты удаления**

Создать `app/hooks/use-delete-project.test.ts`:

- `deleteProject` вызывается с `10`;
- `onMutate(10)` удаляет проект из `["projects","overview"]` и возвращает
  снимок;
- ошибка `500` откатывает снимок и вызывает `notification("error")`;
- `404` вызывает success haptic, `showProjectDeletedToast()` и `onDeleted()`;
- успех вызывает success haptic, `showProjectDeletedToast()` и `onDeleted()`;
- `onSettled` инвалидирует `["projects"]`, `["tasks"]`, `["task-series"]`.

- [ ] **Step 3: Запустить тесты и убедиться, что они падают**

Run:
```bash
npx vitest run app/hooks/use-archive-project.test.ts app/hooks/use-delete-project.test.ts
```
Expected: FAIL — модули не существуют.

- [ ] **Step 4: Реализовать `use-archive-project.ts`**

Общий внутренний helper:

```ts
function invalidateProjectSideEffects(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
  void queryClient.invalidateQueries({ queryKey: ["tasks"] });
  void queryClient.invalidateQueries({ queryKey: ["task-series"] });
}

function createProjectArchiveMutationOptions({
  queryClient,
  haptics,
  archivedAt,
  mutationFn,
  successToast,
  errorToast,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  archivedAt: string | null;
  mutationFn: (projectId: number) => Promise<ProjectResponse>;
  successToast: () => void;
  errorToast: () => void;
}): ProjectArchiveMutationOptions {
  return {
    mutationFn,
    onMutate: async (projectId) => {
      await queryClient.cancelQueries({ queryKey: PROJECT_OVERVIEW_QUERY_KEY });
      const previous = queryClient.getQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
      );

      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (projects) =>
          projects
            ? applyProjectArchived(projects, projectId, archivedAt)
            : projects,
      );

      return { previous };
    },
    onError: (error, projectId, context) => {
      if (error instanceof ApiError && error.status === 404) {
        void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
        return;
      }

      if (context?.previous !== undefined) {
        queryClient.setQueryData(
          PROJECT_OVERVIEW_QUERY_KEY,
          context.previous,
        );
      }

      haptics.notification("error");
      errorToast();
    },
    onSuccess: (project) => {
      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (projects) =>
          projects?.map((item) =>
            item.id === project.id ? project : item,
          ),
      );
      haptics.notification("success");
      successToast();
    },
    onSettled: () => invalidateProjectSideEffects(queryClient),
  };
}
```

Экспортировать обёртки:

```ts
export function createArchiveProjectMutationOptions({
  queryClient,
  haptics,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
}): ProjectArchiveMutationOptions {
  return createProjectArchiveMutationOptions({
    queryClient,
    haptics,
    archivedAt: new Date().toISOString(),
    mutationFn: archiveProject,
    successToast: showProjectArchivedToast,
    errorToast: showProjectArchiveErrorToast,
  });
}

export function createUnarchiveProjectMutationOptions({
  queryClient,
  haptics,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
}): ProjectArchiveMutationOptions {
  return createProjectArchiveMutationOptions({
    queryClient,
    haptics,
    archivedAt: null,
    mutationFn: unarchiveProject,
    successToast: showProjectUnarchivedToast,
    errorToast: showProjectUnarchiveErrorToast,
  });
}

export function useArchiveProject() {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createArchiveProjectMutationOptions({ queryClient, haptics }),
  );
}

export function useUnarchiveProject() {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createUnarchiveProjectMutationOptions({ queryClient, haptics }),
  );
}
```

- [ ] **Step 5: Реализовать `use-delete-project.ts`**

```ts
function finishDeletion({
  queryClient,
  haptics,
  onDeleted,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  onDeleted: () => void;
}): void {
  haptics.notification("success");
  showProjectDeletedToast();
  onDeleted();
}

export function createDeleteProjectMutationOptions({
  queryClient,
  haptics,
  onDeleted,
}: {
  queryClient: QueryClient;
  haptics: TelegramHaptics;
  onDeleted: () => void;
}): DeleteProjectMutationOptions {
  return {
    mutationFn: deleteProject,
    onMutate: async (projectId) => {
      await queryClient.cancelQueries({ queryKey: PROJECT_OVERVIEW_QUERY_KEY });
      const previous = queryClient.getQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
      );

      queryClient.setQueryData<ProjectResponse[]>(
        PROJECT_OVERVIEW_QUERY_KEY,
        (projects) =>
          projects ? removeProject(projects, projectId) : projects,
      );

      return { previous };
    },
    onError: (error, _projectId, context) => {
      if (error instanceof ApiError && error.status === 404) {
        finishDeletion({ queryClient, haptics, onDeleted });
        return;
      }

      if (context?.previous !== undefined) {
        queryClient.setQueryData(
          PROJECT_OVERVIEW_QUERY_KEY,
          context.previous,
        );
      }

      haptics.notification("error");
    },
    onSuccess: () => finishDeletion({ queryClient, haptics, onDeleted }),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task-series"] });
    },
  };
}

export function useDeleteProject(onDeleted: () => void) {
  const queryClient = useQueryClient();
  const { haptics } = useTelegram();

  return useMutation(
    createDeleteProjectMutationOptions({ queryClient, haptics, onDeleted }),
  );
}
```

- [ ] **Step 6: Запустить тесты**

Run:
```bash
npx vitest run app/hooks/use-archive-project.test.ts app/hooks/use-delete-project.test.ts
```
Expected: PASS.

---

### Task 3: Иконки и презентационные компоненты

**Files:**
- Create: `app/assets/icons/ellipsis.svg`
- Create: `app/assets/icons/archive.svg`
- Create: `app/assets/icons/trash.svg`
- Create: `app/assets/icons/projects-icons/leaf.svg`
- Modify: `app/lib/projects/project-icons.ts`
- Create: `app/lib/projects/project-copy.ts`
- Create: `app/components/tasks/projects/project-stats-card.tsx`
- Create: `app/components/tasks/projects/project-card.tsx`
- Create: `app/components/tasks/projects/project-actions-menu.tsx`
- Create: `app/components/tasks/projects/project-menu-position.ts`
- Create: `app/components/tasks/projects/delete-project-modal.tsx`
- Create: `app/components/tasks/projects/create-project-button.tsx`
- Create: `app/components/tasks/projects/archive-projects-row.tsx`
- Create: `app/components/tasks/projects/empty-projects-card.tsx`
- Create: `app/components/tasks/projects/projects-section-header.tsx`
- Test: `app/lib/projects/project-icons.test.ts`
- Test: `app/components/tasks/projects/project-stats-card.test.ts`
- Test: `app/components/tasks/projects/project-card.test.ts`
- Test: `app/components/tasks/projects/project-actions-menu.test.ts`
- Test: `app/components/tasks/projects/project-menu-position.test.ts`
- Test: `app/components/tasks/projects/delete-project-modal.test.ts`
- Test: `app/components/tasks/projects/create-project-button.test.ts`
- Test: `app/components/tasks/projects/archive-projects-row.test.ts`
- Test: `app/components/tasks/projects/empty-projects-card.test.ts`
- Test: `app/components/tasks/projects/projects-section-header.test.ts`

**Interfaces:**
- Produces:
  - `export interface ProjectStatsCardProps { activeCount: number; secondaryValue: number; secondaryLabel: string }`
  - `export interface ProjectCardProps { project: ProjectResponse; menuMode: "active" | "archived"; menuOpen: boolean; onOpenMenu: () => void; onCloseMenu: () => void; onArchive: () => void; onUnarchive: () => void; onDelete: () => void }`
  - `export interface ProjectActionsMenuProps { mode: "active" | "archived"; open: boolean; triggerRef: RefObject<HTMLButtonElement | null>; onClose: () => void; onArchive: () => void; onUnarchive: () => void; onDelete: () => void }`
  - `export interface DeleteProjectModalProps { open: boolean; onOpenChange: (open: boolean) => void; projectName: string; isPending: boolean; error: string | null; onConfirm: () => void }`
  - `export interface CreateProjectButtonProps {}`
  - `export interface ArchiveProjectsRowProps { count: number; onOpen: () => void }`
  - `export interface EmptyProjectsCardProps { text: string }`
  - `export interface ProjectsSectionHeaderProps { title: string; showAllCount?: number; onShowAll?: () => void }`
  - `export interface ProjectMenuPosition { top: number; left: number }`
  - `export function getProjectMenuPosition(trigger: DOMRect, viewport: { width: number; height: number }, menu: { width: number; height: number }, margin?: number): ProjectMenuPosition`
  - `export const PROJECTS_TITLE`, `PROJECTS_SUBTITLE`, `PROJECTS_STATS_PLANNED_LABEL`, `PROJECTS_EMPTY_TEXT`, `CREATE_PROJECT_HINT` (в `project-copy.ts`)
- Consumes: `ProjectResponse`, `getProjectIcon`, `AssetIcon`, `pluralizeRu`, `Modal`, `cn`, project copy constants.

- [ ] **Step 1: Написать падающие тесты иконок**

В `app/lib/projects/project-icons.test.ts` добавить:

```ts
it("maps the leaf project icon", () => {
  expect(getProjectIcon("leaf")).toContain("leaf.svg");
});
```

- [ ] **Step 2: Написать падающие тесты позиции меню**

Создать `app/components/tasks/projects/project-menu-position.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import { getProjectMenuPosition } from "./project-menu-position";

const trigger = {
  top: 100,
  right: 300,
  bottom: 120,
  left: 280,
  width: 20,
  height: 20,
  x: 280,
  y: 100,
  toJSON: () => ({}),
} as DOMRect;

const menu = { width: 177, height: 114 };

describe("getProjectMenuPosition", () => {
  it("opens below and right-aligned to the trigger", () => {
    expect(
      getProjectMenuPosition(trigger, { width: 412, height: 800 }, menu),
    ).toEqual({ top: 124, left: 123 });
  });

  it("clamps to the viewport margins", () => {
    expect(
      getProjectMenuPosition(
        { ...trigger, left: 0, right: 10, x: 0 } as DOMRect,
        { width: 320, height: 800 },
        menu,
      ),
    ).toEqual({ top: 124, left: 16 });
  });

  it("opens above when there is no room below", () => {
    expect(
      getProjectMenuPosition(
        { ...trigger, top: 700, bottom: 720, y: 700 } as DOMRect,
        { width: 412, height: 800 },
        menu,
      ),
    ).toEqual({ top: 582, left: 123 });
  });
});
```

- [ ] **Step 3: Написать падающие тесты карточки статистики**

`project-stats-card.test.ts`:

```ts
it("renders both values, labels and a divider", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectStatsCard, {
      activeCount: 4,
      secondaryLabel: "задач в планах",
      secondaryValue: 18,
    }),
  );

  expect(html).toContain("4");
  expect(html).toContain("активных проекта");
  expect(html).toContain("18");
  expect(html).toContain("задач в планах");
  expect(html).toContain("bg-app-stroke");
  expect(html).toContain("text-app-accent");
  expect(html).not.toContain("dark:");
});
```

- [ ] **Step 4: Написать падающие тесты карточки проекта**

`project-card.test.ts`:

```ts
function project(overrides: Partial<ProjectResponse> = {}): ProjectResponse {
  return {
    id: 1,
    name: "Дом",
    description: null,
    icon: "briefcase",
    color: { id: 1, slug: "blue", name: "Синий", hex: "#16A34A" },
    progress: { total: 10, completed: 4, remaining: 6 },
    archived_at: null,
    created_at: "2026-11-01T10:00:00.000Z",
    updated_at: "2026-11-01T10:00:00.000Z",
    ...overrides,
  };
}

it("renders the name, subtitle and progress with the project color", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectCard, {
      project: project(),
      menuMode: "active",
      menuOpen: false,
      onOpenMenu: () => undefined,
      onCloseMenu: () => undefined,
      onArchive: () => undefined,
      onUnarchive: () => undefined,
      onDelete: () => undefined,
    }),
  );

  expect(html).toContain("Дом");
  expect(html).toContain("6 задач осталось");
  expect(html).toContain("4 из 10 выполнено");
  expect(html).toContain("background-color:#16A34A");
  expect(html).toContain('role="progressbar"');
  expect(html).toContain('aria-label="Действия с проектом «Дом»"');
  expect(html).not.toContain("dark:");
});

it("renders the empty project state with a 4px marker", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectCard, {
      project: project({ progress: { total: 0, completed: 0, remaining: 0 } }),
      menuMode: "active",
      menuOpen: false,
      onOpenMenu: () => undefined,
      onCloseMenu: () => undefined,
      onArchive: () => undefined,
      onUnarchive: () => undefined,
      onDelete: () => undefined,
    }),
  );

  expect(html).toContain("Задач нет");
  expect(html).toContain("width:4px");
});
```

- [ ] **Step 5: Написать падающие тесты меню**

`project-actions-menu.test.ts`:

```ts
it("renders active project actions with a disabled edit item", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectActionsMenu, {
      mode: "active",
      open: true,
      triggerRef: { current: null },
      onClose: () => undefined,
      onArchive: () => undefined,
      onUnarchive: () => undefined,
      onDelete: () => undefined,
    }),
  );

  expect(html).toContain('role="menu"');
  expect(html).toContain("Редактировать");
  expect(html).toContain("Перенести в архив");
  expect(html).toContain("Удалить");
  expect(html).toContain('aria-disabled="true"');
  expect(html).toContain("text-app-destructive");
});

it("renders the unarchive action for archived projects", () => {
  const html = renderToStaticMarkup(
    createElement(ProjectActionsMenu, {
      mode: "archived",
      open: true,
      triggerRef: { current: null },
      onClose: () => undefined,
      onArchive: () => undefined,
      onUnarchive: () => undefined,
      onDelete: () => undefined,
    }),
  );

  expect(html).toContain("Восстановить из архива");
  expect(html).not.toContain("Перенести в архив");
});

it("renders nothing when closed", () => {
  expect(
    renderToStaticMarkup(
      createElement(ProjectActionsMenu, {
        mode: "active",
        open: false,
        triggerRef: { current: null },
        onClose: () => undefined,
        onArchive: () => undefined,
        onUnarchive: () => undefined,
        onDelete: () => undefined,
      }),
    ),
  ).toBe("");
});
```

- [ ] **Step 6: Написать падающие тесты модалки удаления**

По образцу `app/components/tasks/detail/delete-task-modal.test.ts`: мокнуть
`~/components/ui/modal`, захватить props. Проверить:

- `open`, `labelledBy`, `describedBy`;
- заголовок «Вы точно хотите удалить проект Дом?»;
- предупреждение «Все задачи проекта также будут удалены»;
- ошибка `role="alert"`;
- `isPending` → disabled у обеих кнопок, `aria-busy`, `closeOnEscape={false}`
  и `closeOnOverlayClick={false}`;
- «Удалить проект» и «Отмена».

- [ ] **Step 7: Написать падающие тесты остальных примитивов**

- `create-project-button.test.ts`: текст «Создать проект»,
  `aria-disabled="true"`, `bg-app-card`, `text-app-accent`, нет `dark:`.
- `archive-projects-row.test.ts`: ссылка на `/tasks/projects/archive`,
  текст, счётчик, `archive.svg`, chevron; рендер обернуть в `MemoryRouter`.
- `empty-projects-card.test.ts`: текст, `🫠`, `aria-hidden` эмодзи,
  `bg-app-card`, `text-app-text-secondary`.
- `projects-section-header.test.ts`: заголовок; при `showAllCount` — кнопка
  «Посмотреть все (N)» с `aria-label`, при отсутствии — нет.

- [ ] **Step 8: Запустить тесты и убедиться, что они падают**

Run:
```bash
npx vitest run app/lib/projects/project-icons.test.ts app/components/tasks/projects
```
Expected: FAIL — модули не существуют.

- [ ] **Step 9: Добавить иконки**

Создать SVG под `app/assets/icons/`:

- `ellipsis.svg` — три горизонтальные точки, stroke `currentColor`;
- `archive.svg` — контурная коробка архива, stroke `currentColor`;
- `trash.svg` — контурная корзина, stroke `currentColor`;
- `projects-icons/leaf.svg` — контурный лист, stroke `currentColor`.

Добавить импорт `leafIcon` и маппинг `leaf: leafIcon` в
`app/lib/projects/project-icons.ts`.

- [ ] **Step 10: Реализовать `project-copy.ts`**

Создать константы текстов из Global Constraints, чтобы views, skeleton и
error использовали одинаковые строки. Как минимум экспортировать точные
имена, которые используют views:

```ts
export const PROJECTS_TITLE = "Проекты";
export const PROJECTS_SUBTITLE = "Важное - по своим местам";
export const PROJECTS_STATS_PLANNED_LABEL = "задач в планах";
export const PROJECTS_EMPTY_TEXT = "Действующие проекты отсутствуют";
export const CREATE_PROJECT_HINT =
  "Разделяйте большие планы на маленькие шаги.";
```

- [ ] **Step 11: Реализовать `getProjectMenuPosition`**

```ts
export interface ProjectMenuPosition {
  top: number;
  left: number;
}

export function getProjectMenuPosition(
  trigger: DOMRect,
  viewport: { width: number; height: number },
  menu: { width: number; height: number },
  margin = 16,
): ProjectMenuPosition {
  const preferredTop = trigger.bottom + 4;
  const top =
    preferredTop + menu.height <= viewport.height - margin
      ? preferredTop
      : Math.max(margin, trigger.top - menu.height - 4);
  const preferredLeft = trigger.right - menu.width;
  const left = Math.min(
    Math.max(margin, preferredLeft),
    Math.max(margin, viewport.width - menu.width - margin),
  );

  return { top, left };
}
```

- [ ] **Step 12: Реализовать `ProjectStatsCard`**

Разметка:

```tsx
<div className="rounded-[25px] bg-app-card p-[15px]">
  <div className="flex min-h-[51px] items-center gap-[15px]">
    <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
      <span className="text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-text">
        {activeCount}
      </span>
      <span className="text-[12px] leading-[1.4] text-app-text-secondary">
        активных проекта
      </span>
    </div>
    <span aria-hidden="true" className="h-[51px] w-px bg-app-stroke" />
    <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
      <span className="text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-accent">
        {secondaryValue}
      </span>
      <span className="text-[12px] leading-[1.4] text-app-text-secondary">
        {secondaryLabel}
      </span>
    </div>
  </div>
</div>
```

- [ ] **Step 13: Реализовать `ProjectCard`**

Все интерактивные элементы в этой задаче (menu trigger, пункты меню,
«Создать проект», строка архива, «Посмотреть все», кнопки модалки) получают
`focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent`.
В тестах `CreateProjectButton`, `ArchiveProjectsRow`, `ProjectsSectionHeader`
и `DeleteProjectModal` проверить наличие `focus-visible:outline-app-accent`.

Требования:

- `relative flex min-h-[165px] flex-col gap-[11px] rounded-[25px] bg-app-card p-[15px]`.
- Верхняя строка `flex items-center justify-between`.
- Иконка:
  ```tsx
  <span style={{ color: project.color.hex }}>
    <AssetIcon className="size-[26px]" src={getProjectIcon(project.icon)} />
  </span>
  ```
- Кнопка «⋯»:
  - `button type="button"`, `aria-label={`Действия с проектом «${project.name}»`}`,
    `aria-haspopup="menu"`, `aria-expanded={menuOpen}`;
  - визуально `size-[18px]`, область нажатия через `-m-[9px] p-[9px]`;
  - `text-app-text-secondary`;
  - `onClick={() => (menuOpen ? onCloseMenu() : onOpenMenu())}` — повторное
    нажатие закрывает меню.
- Название:
  `min-w-0 truncate text-[15px] font-semibold leading-[18px] text-app-text`.
- Подпись:
  `min-w-0 truncate text-[12px] leading-[1.4] text-app-text-secondary`.
- Прогресс:
  - трек `h-1 w-full overflow-hidden rounded-full bg-app-track`;
  - заполнение `h-full rounded-full` с inline
    `backgroundColor: project.color.hex` и
    `style={{ width: progressWidth }}`;
  - `role="progressbar"`, `aria-label={`Прогресс проекта «${project.name}»`}`,
    `aria-valuemin={0}`, `aria-valuemax={progressMax}`,
    `aria-valuenow={progressValue}`;
  - подпись `text-[10px] leading-[1.4] text-app-text-secondary`,
    текст из `getProjectProgressText(project)`.
- Рендерить `ProjectActionsMenu` при `menuOpen`.
- `triggerRef` создать через `useRef<HTMLButtonElement>(null)`.
- Не добавлять обработчик на саму карточку.

- [ ] **Step 14: Реализовать `ProjectActionsMenu`**

Требования:

- `open === false` → `null`.
- `useEffect` для Escape, `scroll`, `resize` и `document.pointerdown`; клик
  вне меню/триггера закрывает; при закрытии вернуть фокус на
  `triggerRef.current`.
- `useLayoutEffect` для измерения `triggerRef.current` и меню; вычислить
  `getProjectMenuPosition`; до измерения `visibility: "hidden"`.
- Разметка:
  - без полноэкранного backdrop, чтобы не блокировать скролл; закрытие вне —
    через `document.pointerdown`;
  - меню `fixed z-50 flex w-[177px] flex-col gap-[12px] rounded-[25px] border border-app-stroke bg-app-card p-[15px]`,
    `role="menu"`, `aria-label="Действия с проектом"`;
  - пункты — `button role="menuitem"` с `h-5 w-full gap-[5px] text-[13px]`;
  - «Редактировать» — `aria-disabled="true"`, без `onClick`;
  - «Перенести в архив» / «Восстановить из архива» — по `mode`;
  - «Удалить» — `text-app-destructive`.
- Фокус на первый пункт через `ref` и `useEffect`.
- Иконки `edit.svg`, `archive.svg`, `trash.svg` `size-5`.

- [ ] **Step 15: Реализовать `DeleteProjectModal`**

Скопировать структуру `DeleteTaskModal`, заменив тексты:

- `labelledBy="delete-project-title"`;
- `describedBy="delete-project-description"`;
- заголовок:
  ```tsx
  <h2 id="delete-project-title" className="text-[13px] leading-[1.4] text-app-text">
    Вы точно хотите удалить проект{" "}
    <span className="font-semibold">{projectName}</span>?
  </h2>
  ```
- описание «Все задачи проекта также будут удалены»;
- ошибка `role="alert"` при `error`;
- кнопка «Удалить проект» `h-[48px]`, при `isPending` — `disabled` и
  `aria-busy="true"`;
- «Отмена» `h-[50px]`, при `isPending` — `disabled`; `initialFocusRef`;
- при `isPending` — `closeOnEscape={false}` и
  `closeOnOverlayClick={false}`.

- [ ] **Step 16: Реализовать остальные примитивы**

- `CreateProjectButton`:
  ```tsx
  <button
    aria-disabled="true"
    className="h-[50px] w-full rounded-[25px] bg-app-card text-[15px] font-semibold text-app-accent"
    type="button"
  >
    Создать проект
  </button>
  ```
- `ArchiveProjectsRow` — `Link to="/tasks/projects/archive"`:
  - `flex h-[50px] w-full items-center gap-3 rounded-[25px] bg-app-card px-4`;
  - `archive.svg` `21×21` `text-app-text-secondary`;
  - текст «Архив проектов» `text-[14px] leading-[1.4] text-app-text flex-1`;
  - счётчик `text-[13px] leading-[1.4] text-app-text-secondary`;
  - chevron `24×24` `text-app-text-secondary`;
  - `onClick={onOpen}`; focus-классы из шага 13.
- `EmptyProjectsCard` — `rounded-[25px] bg-app-card p-[15px]`, внутри
  `flex min-h-[90px] flex-col items-center justify-center gap-[6px]`,
  эмодзи `text-[50px] leading-[1.3]` с `aria-hidden`, текст
  `text-[15px] leading-[1.3] text-app-text-secondary`.
- `ProjectsSectionHeader`:
  - контейнер `flex items-center justify-between gap-[5px] px-[15px]`;
  - заголовок `text-[15px] font-semibold leading-[1.4] text-app-text-secondary`;
  - кнопка «Посмотреть все (N)» `text-[13px] leading-[1.4] text-app-accent`,
    `aria-label={`Посмотреть все проекты: ${N}`}`, focus-классы из шага 13;
  - кнопка рендерится только при переданных `showAllCount` и `onShowAll`.

- [ ] **Step 17: Запустить тесты**

Run:
```bash
npx vitest run app/lib/projects/project-icons.test.ts app/components/tasks/projects
```
Expected: PASS.

---

### Task 4: Экраны, скелетоны и ошибки

**Files:**
- Create: `app/components/tasks/projects/projects-view.tsx`
- Create: `app/components/tasks/projects/archive-projects-view.tsx`
- Create: `app/components/tasks/projects/projects-page-skeleton.tsx`
- Create: `app/components/tasks/projects/archive-projects-skeleton.tsx`
- Create: `app/components/tasks/projects/projects-error-view.tsx`
- Create: `app/components/tasks/projects/projects-inline-error.tsx`
- Test: `app/components/tasks/projects/projects-view.test.ts`
- Test: `app/components/tasks/projects/archive-projects-view.test.ts`
- Test: `app/components/tasks/projects/projects-skeleton.test.ts`
- Test: `app/components/tasks/projects/projects-error.test.ts`

**Interfaces:**
- Produces:
  - `export interface ProjectsViewProps { overview: ProjectOverview; showAll: boolean; openMenuProjectId: number | null; inlineError: ReactNode; onSelectSegment: (id: TaskSegmentId) => void; onOpenArchive: () => void; onShowAll: () => void; onOpenMenu: (projectId: number) => void; onCloseMenu: () => void; onArchive: (projectId: number) => void; onDelete: (project: ProjectResponse) => void }`
  - `export interface ArchiveProjectsViewProps { overview: ProjectOverview; openMenuProjectId: number | null; inlineError: ReactNode; onSelectSegment: (id: TaskSegmentId) => void; onOpenMenu: (projectId: number) => void; onCloseMenu: () => void; onUnarchive: (projectId: number) => void; onDelete: (project: ProjectResponse) => void }`
  - `export interface ProjectsErrorViewProps { variant: "list" | "archive"; onRetry: () => void; onSelectSegment: (id: TaskSegmentId) => void }`
  - `export interface ProjectsInlineErrorProps { onRetry: () => void }`
- Consumes: `TaskSegments`, `ProjectStatsCard`, `ProjectCard`, `CreateProjectButton`, `ArchiveProjectsRow`, `EmptyProjectsCard`, `ProjectsSectionHeader`, copy constants, `Skeleton`, `CONTENT_BOTTOM_PADDING`.

- [ ] **Step 1: Написать падающие тесты `ProjectsView`**

`ArchiveProjectsRow` внутри view использует `Link`, поэтому рендер
оборачивать в `MemoryRouter`.

Проверить:

- непустой список: сегменты `value="projects"`, заголовок «Проекты»,
  подпись, статистика `4 / 18`, «Создать проект», подсказка, архивный счётчик
  `2`, заголовок «Мои проекты», 4 карточки; порядок через `indexOf`:
  `«Создать проект» < «Архив проектов» < «Мои проекты»`;
- пустой список: `0 / 0`, пустая карточка «Действующие проекты отсутствуют»,
  архивный счётчик `0`, кнопка создания и подсказка идут после строки архива;
  порядок проверять через `indexOf`:
  `«Действующие проекты отсутствуют» < «Архив проектов» < «Создать проект» <
  «Разделяйте большие планы…»`;
- `active.length = 5`, `showAll=false` → 4 карточки и
  «Посмотреть все (5)»; `showAll=true` → 5 карточек и нет ссылки;
- «Создать проект» имеет `aria-disabled="true"`;
- нет `dark:`;
- нижняя навигация не рендерится внутри view (её рендерит route).

- [ ] **Step 2: Написать падающие тесты `ArchiveProjectsView`**

Проверить:

- непустой архив: заголовок «Архив проектов», подпись, статистика
  `4 / 18` с подписью «выполненных задач», секция «Проекты», карточки;
- пустой архив: нет статистики, нет кнопки создания/строки архива, есть
  «Архив проектов пуст»;
- меню карточек в режиме `archived`.

- [ ] **Step 3: Написать падающие тесты скелетонов**

Проверить `role="status"`, `aria-busy="true"`, `aria-label`:
«Загружаем проекты» / «Загружаем архив проектов», наличие сегментов,
геометрию (ключевые классы `h-[50px]`, `min-h-[165px]`).

- [ ] **Step 4: Написать падающие тесты ошибок**

- `ProjectsErrorView` list: сегменты, «Проекты», подпись,
  `role="alert"`, «Не удалось загрузить проекты», «Повторить».
- archive: «Архив проектов», соответствующая подпись.
- `ProjectsInlineError`: `role="alert"`, «Не удалось обновить проекты»,
  «Повторить».

- [ ] **Step 5: Запустить тесты и убедиться, что они падают**

Run: `npx vitest run app/components/tasks/projects`
Expected: FAIL — views/skeletons/errors не существуют.

- [ ] **Step 6: Реализовать `ProjectsView`**

Структура:

```tsx
<div className="flex flex-1 flex-col gap-2">
  <div className="pb-[15px] pt-[15px]">
    <TaskSegments onSelect={onSelectSegment} value="projects" />
  </div>
  <div className="flex flex-col gap-[5px] px-[15px]">
    <h1 className="break-words text-[24px] font-bold leading-[29px] tracking-[-0.8px] text-app-text">
      {PROJECTS_TITLE}
    </h1>
    <p className="text-[13px] leading-[1.4] text-app-text-secondary">
      {PROJECTS_SUBTITLE}
    </p>
  </div>
  {inlineError}
  <ProjectStatsCard
    activeCount={overview.stats.activeCount}
    secondaryLabel={PROJECTS_STATS_PLANNED_LABEL}
    secondaryValue={overview.stats.plannedTasks}
  />
  {overview.active.length === 0 ? (
    <>
      <ProjectsSectionHeader title="Мои проекты" />
      <EmptyProjectsCard text={PROJECTS_EMPTY_TEXT} />
      <ArchiveProjectsRow count={overview.archived.length} onOpen={onOpenArchive} />
      <div className="flex flex-col gap-[10px]">
        <CreateProjectButton />
        <p className="text-[13px] leading-[1.4] text-app-text-secondary">
          {CREATE_PROJECT_HINT}
        </p>
      </div>
    </>
  ) : (
    <>
      <div className="flex flex-col gap-[10px]">
        <CreateProjectButton />
        <p className="text-[13px] leading-[1.4] text-app-text-secondary">
          {CREATE_PROJECT_HINT}
        </p>
      </div>
      <ArchiveProjectsRow count={overview.archived.length} onOpen={onOpenArchive} />
      <section className="flex flex-col gap-2 pt-4">
        <ProjectsSectionHeader
          onShowAll={
            overview.active.length > 4 && !showAll ? onShowAll : undefined
          }
          showAllCount={
            overview.active.length > 4 && !showAll
              ? overview.active.length
              : undefined
          }
          title="Мои проекты"
        />
        <div className="grid grid-cols-2 gap-x-[10px] gap-y-2">
          {visibleProjects.map((project) => (
            <ProjectCard
              key={project.id}
              menuMode="active"
              menuOpen={openMenuProjectId === project.id}
              onArchive={() => onArchive(project.id)}
              onCloseMenu={onCloseMenu}
              onDelete={() => onDelete(project)}
              onOpenMenu={() => onOpenMenu(project.id)}
              onUnarchive={() => undefined}
              project={project}
            />
          ))}
        </div>
      </section>
    </>
  )}
</div>
```

`visibleProjects = showAll ? overview.active : overview.active.slice(0, 4)`.
Для активного режима `onUnarchive` карточки передаётся no-op: пункт
восстановления в этом режиме не рендерится.

- [ ] **Step 7: Реализовать `ArchiveProjectsView`**

- Сегменты, заголовок «Архив проектов» / подпись
  «Тут хранятся архивы ваших проектов, при необходимости вы можете их
  восстановить.» с теми же классами, что в `ProjectsView`, затем
  `{inlineError}`.
- `overview.archived.length > 0` → `ProjectStatsCard` с `completedTasks` и
  подписью «выполненных задач».
- Секция «Проекты», сетка всех `overview.archived`.
- Пусто → `EmptyProjectsCard text="Архив проектов пуст"`.
- Никаких `CreateProjectButton`, `ArchiveProjectsRow`, подсказки.
- Для архивного режима `onArchive` карточки передаётся no-op: пункт
  «Перенести в архив» в этом режиме не рендерится.

- [ ] **Step 8: Реализовать скелетоны**

`ProjectsPageSkeleton`:

- `role="status"`, `aria-busy`, `aria-label="Загружаем проекты"`.
- Сегменты `Skeleton h-[50px] rounded-[36px]`.
- Заголовок `h-[29px] w-2/3`, подпись `h-[18px] w-1/3`.
- Карточка статистики `h-[81px] rounded-[25px]`.
- Кнопка `h-[50px]`, подсказка `h-[18px]`.
- Строка архива `h-[50px]`.
- Заголовок секции `h-[18px]`, две строки карточек по `h-[165px]`.

`ArchiveProjectsSkeleton` — то же без кнопки/строки архива; подпись в две
строки; `aria-label="Загружаем архив проектов"`.

- [ ] **Step 9: Реализовать ошибки**

`ProjectsErrorView` — сегменты, заголовок/подпись по варианту, карточка
`rounded-[25px] bg-app-card p-[15px]` с `role="alert"`:
«Не удалось загрузить проекты» `text-[17px] font-semibold leading-[1.3]`
и «Повторить» `text-[15px] font-semibold text-app-accent`.
`ProjectsInlineError` — `rounded-[25px] bg-app-card p-[15px]`,
`role="alert"`, «Не удалось обновить проекты» `text-[13px] leading-[1.4]`
и «Повторить» `text-[13px] font-semibold text-app-accent`.
Кнопки «Повторить» получают
`focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent`;
в тестах ошибок проверить этот класс.

- [ ] **Step 10: Запустить тесты**

Run: `npx vitest run app/components/tasks/projects`
Expected: PASS.

---

### Task 5: Маршруты, сегменты и RouteSkeleton

**Files:**
- Modify: `app/routes.ts`
- Create: `app/routes/task-projects.tsx`
- Create: `app/routes/task-projects-archive.tsx`
- Modify: `app/components/tasks/task-segments.tsx`
- Modify: `app/hooks/use-task-segment-navigation.ts`
- Modify: `app/components/layout/route-skeleton.tsx`
- Test: `app/routes/task-projects.test.ts`
- Test: `app/routes/task-projects-archive.test.ts`
- Modify: `app/components/tasks/task-segments.test.ts`
- Modify: `app/hooks/use-task-segment-navigation.test.ts`
- Modify: `app/components/layout/route-skeleton.test.ts`

**Interfaces:**
- Consumes: `projectsOverviewQueryOptions`, `buildProjectOverview`,
  `ProjectsView`, `ArchiveProjectsView`, `ProjectsPageSkeleton`,
  `ArchiveProjectsSkeleton`, `ProjectsErrorView`, `ProjectsInlineError`,
  `DeleteProjectModal`, `useArchiveProject`, `useUnarchiveProject`,
  `useDeleteProject`, `useTaskSegmentNavigation`, `useBottomNavigation`,
  `useTelegramBackButton`, `useTelegram`, `useNavigate`, `navigation helpers`,
  `CONTENT_BOTTOM_PADDING`, `PROJECT_DELETE_ERROR`, `ApiError`.

- [ ] **Step 1: Обновить падающие тесты сегментов**

`app/hooks/use-task-segment-navigation.test.ts`:

```ts
it("navigates to the projects segment", () => {
  const { onSelect } = setup();
  onSelect("projects");
  expect(navigate).toHaveBeenCalledWith("/tasks/projects");
});
```

Удалить/переписать тест «only fires selection for the disabled projects
segment».

`app/components/tasks/task-segments.test.ts` — переименовать тест и
проверить:
```ts
it("enables all task segments including projects", () => {
  const html = render("today");

  expect(html).not.toContain('aria-disabled="true"');
  expect(html.match(/tabindex="-1"/g)?.length).toBe(2);
  expect(html).toContain("Проекты");
});

it("marks the projects segment active on the projects screen", () => {
  const html = render("projects");
  expect(html.match(/aria-selected="true"/g)?.length).toBe(1);
});
```

- [ ] **Step 2: Написать падающие тесты RouteSkeleton**

Добавить:

```ts
it("renders the projects skeleton on the projects path", () => {
  const html = renderAt("/tasks/projects");
  expect(html).toContain("PROJECTS_SKELETON");
  expect(html).not.toContain("DETAIL_SKELETON");
});

it("renders the archive skeleton on the projects archive path", () => {
  const html = renderAt("/tasks/projects/archive");
  expect(html).toContain("ARCHIVE_PROJECTS_SKELETON");
  expect(html).not.toContain("PROJECTS_SKELETON");
});
```

Смокнуть новые skeleton-компоненты.

- [ ] **Step 3: Написать падающие тесты route списка**

По образцу `app/routes/task-project.test.ts` мокнуть:

- `@tanstack/react-query` → `queryOptions: (options) => options` и `useQuery`
  возвращает состояние;
- `useTaskSegmentNavigation`, `useBottomNavigation`, `useTelegram`,
  `useArchiveProject`, `useDeleteProject`;
- `ProjectsView`, `ProjectsPageSkeleton`, `ProjectsErrorView`,
  `ProjectsInlineError`, `DeleteProjectModal`;
- `BottomNavigationDock` для проверки `active`.

Проверить:

- `meta` — «Проекты — Milly»;
- pending → `ProjectsPageSkeleton`;
- ошибка без данных → `ProjectsErrorView variant="list"` и `onRetry`;
- данные → `ProjectsView` получает `overview`, `showAll`, обработчики;
- `onOpenArchive` вызывает `haptics.selection`; переход обеспечивает `Link`
  в `ArchiveProjectsRow` (проверяется в компонентном тесте);
- `onOpenMenu` ставит id, `onCloseMenu` сбрасывает;
- `onArchive(10)` вызывает `archiveMutation.mutate(10)`;
- `onDelete(project)` открывает `DeleteProjectModal` с именем;
- `onConfirm` вызывает `deleteMutation.mutate(10)`;
- `onDeleted` закрывает модалку;
- нижняя навигация `active="tasks"`;
- сегмент `value="projects"`.

- [ ] **Step 4: Написать падающие тесты route архива**

Проверить:

- `meta` — «Архив проектов — Milly»;
- pending → `ArchiveProjectsSkeleton`;
- пустой архив → `ArchiveProjectsView` с пустым `overview`;
- `useTelegramBackButton` получает обработчик; fallback `/tasks/projects`
  при `shouldGoBack` false, `navigate(-1)` при true;
- `onUnarchive(10)` вызывает `unarchiveMutation.mutate(10)`;
- `onDelete`/`onConfirm` работают как в списке;
- нижняя навигация `active="tasks"`.

- [ ] **Step 5: Запустить тесты и убедиться, что они падают**

Run:
```bash
npx vitest run app/routes/task-projects.test.ts app/routes/task-projects-archive.test.ts app/components/layout/route-skeleton.test.ts app/components/tasks/task-segments.test.ts app/hooks/use-task-segment-navigation.test.ts
```
Expected: FAIL.

- [ ] **Step 6: Обновить маршруты**

`app/routes.ts`:

```ts
route("tasks/projects", "routes/task-projects.tsx"),
route("tasks/projects/archive", "routes/task-projects-archive.tsx"),
route("tasks/:id", "routes/task-detail.tsx"),
```

Статические маршруты — до `tasks/:id`.

- [ ] **Step 7: Включить сегмент «Проекты»**

`app/components/tasks/task-segments.tsx` — убрать `disabled: true`.
`app/hooks/use-task-segment-navigation.ts` — добавить
`projects: "/tasks/projects"`.

- [ ] **Step 8: Реализовать route списка**

```tsx
export function meta({}: Route.MetaArgs) {
  return [
    { title: "Проекты — Milly" },
    { name: "description", content: "Проекты в Milly" },
  ];
}

export default function TaskProjects() {
  const { haptics } = useTelegram();
  const onSelectTab = useBottomNavigation();
  const onSelectSegment = useTaskSegmentNavigation();
  const query = useQuery(projectsOverviewQueryOptions);
  const archiveMutation = useArchiveProject();
  const [openMenuProjectId, setOpenMenuProjectId] = useState<number | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ProjectResponse | null>(null);
  const [showAll, setShowAll] = useState(false);
  const deleteMutation = useDeleteProject(() => setDeleteTarget(null));

  const overview = useMemo(
    () => (query.data ? buildProjectOverview(query.data) : undefined),
    [query.data],
  );

  function handleOpenArchive() {
    haptics.selection();
  }

  function handleOpenMenu(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(projectId);
  }

  function handleArchive(projectId: number) {
    haptics.selection();
    setOpenMenuProjectId(null);
    archiveMutation.mutate(projectId);
  }

  function handleDelete(project: ProjectResponse) {
    setOpenMenuProjectId(null);
    deleteMutation.reset();
    setDeleteTarget(project);
    haptics.selection();
  }

  const deleteError =
    deleteMutation.isError &&
    !(
      deleteMutation.error instanceof ApiError &&
      deleteMutation.error.status === 404
    )
      ? PROJECT_DELETE_ERROR
      : null;

  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        style={{ paddingBottom: CONTENT_BOTTOM_PADDING }}
      >
        {query.isPending ? (
          <ProjectsPageSkeleton />
        ) : query.isError && overview === undefined ? (
          <ProjectsErrorView
            onRetry={() => void query.refetch()}
            onSelectSegment={onSelectSegment}
            variant="list"
          />
        ) : overview === undefined ? null : (
          <ProjectsView
            inlineError={
              query.isError ? (
                <ProjectsInlineError onRetry={() => void query.refetch()} />
              ) : null
            }
            onArchive={handleArchive}
            onCloseMenu={() => setOpenMenuProjectId(null)}
            onDelete={handleDelete}
            onOpenArchive={handleOpenArchive}
            onOpenMenu={handleOpenMenu}
            onSelectSegment={onSelectSegment}
            onShowAll={() => {
              haptics.selection();
              setShowAll(true);
            }}
            openMenuProjectId={openMenuProjectId}
            overview={overview}
            showAll={showAll}
          />
        )}
      </div>
      <BottomNavigationDock active="tasks" onSelect={onSelectTab} />
      <DeleteProjectModal
        error={deleteError}
        isPending={deleteMutation.isPending}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(deleteTarget.id);
        }}
        onOpenChange={(open) => {
          if (!open) {
            deleteMutation.reset();
            setDeleteTarget(null);
          }
        }}
        open={deleteTarget !== null}
        projectName={deleteTarget?.name ?? ""}
      />
    </main>
  );
}
```

`inlineError` рендерится внутри view сразу после заголовка/подписи, чтобы
баннер был под заголовком, а не над сегментами. В route-тестах проверять, что
при `query.isError` с данными в `ProjectsView` передан `ProjectsInlineError`.

- [ ] **Step 9: Реализовать route архива**

Аналогично, но:

- `useUnarchiveProject`;
- `inlineError` передаётся в `ArchiveProjectsView` так же, как в списке;
- `handleBack`:
  ```ts
  function handleBack() {
    haptics.selection();
    if (shouldGoBack(window.history.state)) {
      void navigate(-1);
      return;
    }
    void navigate("/tasks/projects");
  }
  useTelegramBackButton(handleBack);
  ```
- `ArchiveProjectsView`;
- `ArchiveProjectsSkeleton`;
- `ProjectsErrorView variant="archive"`;
- `DeleteProjectModal` тот же;
- `meta`.

- [ ] **Step 10: Обновить RouteSkeleton**

Добавить импорты и проверки:

```ts
const isProjectsArchive =
  pathname === "/tasks/projects/archive" ||
  pathname === "/tasks/projects/archive/";
const isProjects =
  pathname === "/tasks/projects" || pathname === "/tasks/projects/";

if (pathname.startsWith("/tasks")) {
  return (
    <main className="flex flex-1 flex-col">
      <div
        className="flex flex-1 flex-col gap-2 px-4"
        style={{ paddingBottom: CONTENT_BOTTOM_PADDING }}
      >
        {isProjects ? (
          <ProjectsPageSkeleton />
        ) : isProjectsArchive ? (
          <ArchiveProjectsSkeleton />
        ) : isSearch ? (
          <SearchTasksPageSkeleton />
        ) : isTaskLabels ? (
          <TaskLabelsSkeleton />
        ) : isTaskProject ? (
          <TaskProjectSkeleton />
        ) : isTaskPriority ? (
          <TaskPrioritySkeleton />
        ) : isTaskReminders ? (
          <TaskRemindersSkeleton />
        ) : isTaskDetail ? (
          <TaskDetailSkeleton />
        ) : (
          <TodayTasksSkeleton />
        )}
      </div>
    </main>
  );
}
```

Порядок проверок: `isProjects`/`isProjectsArchive` до `isTaskDetail`.

- [ ] **Step 11: Запустить тесты**

Run:
```bash
npx vitest run app/routes/task-projects.test.ts app/routes/task-projects-archive.test.ts app/components/layout/route-skeleton.test.ts app/components/tasks/task-segments.test.ts app/hooks/use-task-segment-navigation.test.ts
```
Expected: PASS.

---

### Task 6: Документация и финальная проверка

**Files:**
- Modify: `AGENTS.md`
- Create: `docs/agents/features/projects.md`
- Modify: `docs/agents/structure.md`
- Modify: `docs/agents/data-and-state.md`
- Modify: `docs/agents/ui.md`
- Modify: `docs/agents/qa.md`
- Create: `docs/specs/2026-11-10-projects-list-archive/spec.md` (создан)
- Create: `docs/specs/2026-11-10-projects-list-archive/plan.md` (этот файл)

- [ ] **Step 1: Обновить `AGENTS.md`**

- В таблицу «Тема → файл» добавить `docs/agents/features/projects.md`.
- В «Быстрая карта» добавить маршруты `/tasks/projects` и
  `/tasks/projects/archive`, папку `app/components/tasks/projects/`,
  хуки `use-archive-project.ts`, `use-delete-project.ts`,
  `app/lib/projects/project-overview.ts`.
- В инварианты добавить:
  - сегмент «Проекты» включён; нижняя навигация `tasks`; FAB нет;
  - один запрос обзора `["projects","overview"]` с
    `include_archived=true`;
  - статистика, карточки, меню, архивация/восстановление/удаление;
  - создание/редактирование неактивны;
  - инвалидации `["projects"]`, `["tasks"]`, `["task-series"]`.
- В проверку перед завершением сослаться на QA-раздел.

- [ ] **Step 2: Создать `docs/agents/features/projects.md`**

Кратко описать:

- маршруты и сегмент;
- данные/ключ обзора;
- статистику;
- карточки и прогресс;
- «Посмотреть все»;
- меню и disabled edit;
- архивацию/восстановление/удаление, `404`, тосты, haptics;
- пустые/загрузочные/ошибочные состояния;
- BackButton;
- создание/редактирование вне scope;
- QA-раздел.

- [ ] **Step 3: Обновить `docs/agents/structure.md`**

- `app/lib/projects/` — обзор, CRUD-архив, иконки;
- `app/components/tasks/projects/` — экраны и компоненты;
- `app/hooks/use-archive-project.ts`, `use-delete-project.ts`;
- `routes/task-projects.tsx`, `routes/task-projects-archive.tsx`.

- [ ] **Step 4: Обновить `docs/agents/data-and-state.md`**

- Ключ `["projects","overview"]`, `include_archived=true`;
- мутации и инвалидации;
- `404` как успех для архива/удаления;
- создание/редактирование не подключены.

- [ ] **Step 5: Обновить `docs/agents/ui.md`**

- Карточка проекта: иконка цвета проекта `26×26`, название, подпись,
  прогресс `h-1`, `4px` при `total === 0`;
- статистика `81px`;
- меню `177×114`, `p-15`, gap `12`, border `app-stroke`;
- модалка удаления;
- отступы/типографика;
- только `app-*`, inline цвет проекта — исключение.

- [ ] **Step 6: Обновить `docs/agents/qa.md`**

Добавить разделы `/tasks/projects` и `/tasks/projects/archive`:

- вход через сегмент;
- заголовок/подпись/статистика;
- карточки и прогресс;
- «Посмотреть все» при >4;
- меню, disabled edit, архив/восстановление, удаление;
- пустые состояния;
- ошибки/загрузка/фоновый refetch;
- `404` мутации;
- light/dark, 320/412/448, safe-area;
- BackButton и fallback;
- SSR без данных, meta;
- отсутствие FAB, нижняя навигация `tasks`.

- [ ] **Step 7: Полная проверка**

Run: `npm test`
Expected: PASS.
Run: `npm run typecheck`
Expected: PASS.
Run: `npm run build`
Expected: PASS.
Run:
```bash
npm run build
PORT=3000 npm start &
curl -s http://localhost:3000/tasks/projects | grep -E "Загружаем проекты|Проекты" || true
curl -s http://localhost:3000/tasks/projects/archive | grep -E "Загружаем архив проектов|Архив проектов" || true
```
Expected: SSR-ответ не содержит названий/прогресса проектов; допустим только
скелетон. Остановить сервер после проверки.

---

## Self-Review

- **Spec coverage:** FR-1 → Task 5; FR-2 → Tasks 1–2; FR-3–FR-7 → Tasks 3–4; FR-8–FR-9 → Tasks 3, 5; FR-10–FR-12 → Tasks 4–5; FR-13 → Tasks 3–5; FR-14 → Tasks 1–6. Все пункты покрыты.
- **Step scan:** каждый шаг содержит файл, сигнатуру, тестовые assertions и команду; открытых «handle edge cases» нет.
- **Type consistency:** `ProjectOverview`, `ProjectCardSummary`, `ProjectCardProps`, `ProjectActionsMenuProps`, `DeleteProjectModalProps`, `ProjectsViewProps`, `ArchiveProjectsViewProps` используются одинаково во всех задачах; `projectId` везде `number`, `archived_at` — `string | null`.
- **Review Focus:** статистика/порядок блоков/«Посмотреть все» покрыты Task 4; меню и disabled edit — Task 3; оптимистичные мутации/откат/404 — Task 2; маршруты/BackButton/RouteSkeleton — Task 5; SSR/темы/QA — Task 6.
- **Figma deviations:** существующие заполненные иконки проектов, светлые архивные тексты, неактивные create/edit, вычисляемая статистика, «Задачи» вместо «Главная» — зафиксированы в spec и Global Constraints.
