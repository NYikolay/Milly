# Провайдеры, данные и состояние

- `root.tsx` оборачивает приложение в `AppProviders`; глобальные провайдеры добавлять туда, а не в отдельные route-модули.
- `QueryClient` создаётся через `useState` внутри провайдера — так он не шарится между SSR-запросами.
- Данные маршрута загружать через `loader` / `clientLoader`, мутации — через `action` / `clientAction`. Для клиентских запросов использовать React Query.
- Node-зависимый код держать в `*.server.ts` и вызывать из loader/action, не из браузерных компонентов.
- Zustand — только для клиентского UI-состояния, когда оно действительно
  появляется. `QuickAddComposer` владеет per-composer vanilla-стором
  (`quick-add-store.ts`) через context (`quick-add-store-provider.tsx`):
  `draft`, `activeStep`, `stepDraft`, `remindersAmountInput`, `now`, `error`
  живут там; RHF остаётся обработчиком и валидатором формы. Persistence нет,
  модульного стора нет.
- Формы — `react-hook-form` + схемы `zod`; не дублировать валидацию вручную.
- API-слой — `app/lib/api/`. Все запросы идут через `apiRequest` / `requestJson`;
  не разбрасывать `fetch` по компонентам. База API — `VITE_API_BASE_URL`
  (по умолчанию `/api/v1`), ошибки — `ApiError` / `ApiNetworkError`.
- Палитра цветов — `app/lib/colors/` (`fetchColorPalette`,
  `colorsQueryOptions`): `GET /color-palette` через `apiRequest`, ключ
  `["colors"]`, порядок цветов — backend. В шторке создания метки запрос
  включается только при открытой шторке (`enabled: open`), на
  `/tasks/projects/new` — при монтировании экрана. Фоновый refetch и его
  ошибка не заменяют закэшированную палитру состояниями загрузки/ошибки.
  Состояния и выбор первого активного цвета — общий
  `app/lib/colors/color-picker.ts` (`getColorPickerState`,
  `pickInitialColorId`).
- Создание метки — `createLabel` (`POST /labels`, тело
  `{ name, color_id }`) и `useCreateLabel`: успех вставляет метку в
  закэшированный `["labels"]` в порядке backend (`lower(name)`, затем
  `id`), инвалидирует `["labels"]`, вызывает success haptic и toast
  «Метка создана»; ошибка вызывает error haptic и передаёт ошибку в UI,
  кэш меток не меняется. Создание метки не меняет задачу: `["tasks"]` и
  `["tasks","detail",...]` не трогаются, `PATCH /tasks/{id}` не
  отправляется, созданная метка не назначается задаче автоматически.
- Обзор проектов — `app/lib/projects/`: `fetchProjectOverview` выполняет
  `GET /projects?limit=100&include_archived=true` и возвращает `items`
  (`next_cursor` игнорируется, пагинации сверх 100 нет), ключ —
  `["projects","overview"]` (`projectsOverviewQueryOptions`). Существующий
  `["projects"]` (`fetchProjects`, `GET /projects?limit=100`) не меняется и
  остаётся источником для выбора проекта задачи и быстрого создания.
  `buildProjectOverview` делит проекты по `archived_at` без пересортировки;
  статистика — активные проекты, сумма `remaining` активных и сумма
  `completed` архивных.
- Архивация/восстановление/удаление — `app/lib/projects/projects-api.ts`
  (`POST /projects/{id}/archive`, `POST /projects/{id}/unarchive`,
  `DELETE /projects/{id}`), хуки `useArchiveProject`/`useUnarchiveProject`,
  `useDeleteProject` и `useProjectDeleteFlow`. `onMutate` оптимистично меняет
  `["projects","overview"]` и сохраняет снимок для отката; не-`404` ошибка
  откатывает кэш, вызывает error haptic и toast (для удаления — inline-ошибку
  в модалке без toast). `404` считается успехом: архив/восстановление не
  откатывают кэш и не показывают error-toast, удаление закрывает модалку,
  даёт success haptic и toast «Проект удалён». `onSettled` инвалидирует
  `["projects"]` и `["tasks"]`; `["task-series"]` не используется.
- Создание проекта — `createProject` (`POST /projects`, тело
  `{ name, description, color_id, icon }`) и `useCreateProject`: успех
  вставляет проект в закэшированные `["projects"]` и
  `["projects","overview"]` через `insertProjectSorted` (сначала активные,
  затем архивные; внутри — `lower(name)`, затем `id`), отсутствующий кэш
  не создаёт; затем инвалидирует `["projects"]` (префикс покрывает обзор),
  вызывает success haptic, toast «Проект создан» и колбэк перехода.
  `["tasks"]` и детали задач не инвалидируются; ошибка
  вызывает error haptic, кэш проектов не меняется и не инвалидируется.
- Редактирование проекта — `fetchProject` (`GET /projects/{id}`) и
  `projectDetailQueryOptions` с ключом `["projects","detail",projectId]`
  (под префиксом `["projects"]`); экран передаёт `initialData` из
  закэшированных `["projects","overview"]`/`["projects"]`. `updateProject` выполняет
  `PATCH /projects/{id}` с `ProjectUpdateInput = Partial<ProjectCreateInput>`.
  `project-update.ts` содержит `buildProjectUpdateInput` (все четыре поля;
  `name` обрезан, пустое описание — `null`) и
  `describeProjectUpdateError` (`409` — ошибка поля названия, `404` —
  «Проект не найден», `400/422/429/5xx`/сеть/прочее — общие тексты).
  `useUpdateProject` не делает оптимистичного обновления: при успехе
  заменяет `["projects","detail",id]` ответом, вставляет/заменяет проект
  в `["projects"]` и `["projects","overview"]` через
  `insertProjectSorted` (если кэш есть), инвалидирует `["projects"]`,
  вызывает success haptic и toast «Проект изменён»; `["tasks"]` не
  инвалидируется. Ошибка вызывает error haptic и не
  меняет кэш проектов; при `404` дополнительно инвалидируются детальный
  ключ и `["projects"]`.
- Редактирование названия/описания задачи — `updateTask`
  (`PATCH /tasks/{id}`, тело только `title`/`description`) и
  `useUpdateTaskContent`: для экземпляра серии тело уходит с выбранной
  областью `scope=this|all` (или `updateTaskOccurrence`), `this`
  отфильтровывает `project_id`/`timezone`/`repeat`/`deadline_at`. При
  успехе обновляет детальный ключ ответом (для occurrence — всегда, для
  persisted — если `updated.id === taskId`) и всегда инвалидирует
  детальный ключ и `["tasks"]`, вызывает success haptic и колбэк
  возврата; `["projects"]` не инвалидируется. Ошибка вызывает error
  haptic; при `404` дополнительно инвалидируется детальный ключ. Чистая
  модель `app/lib/tasks/task-edit.ts`: `TASK_TITLE_MAX_LENGTH = 120`,
  `TASK_DESCRIPTION_MAX_LENGTH = 5000`, `taskEditSchema`/`taskEditResolver`,
  `buildTaskEditInput` (trim названия, пустое описание — `null`),
  `isTaskEditSubmittable`, `describeTaskEditError`.
- Расписание задачи — `app/lib/tasks/repeat.ts` (`TaskRepeat`, пресеты,
  summary, подсказки, `clampRepeatUntil`, `isRepeatEqual`) и
  `app/lib/tasks/schedule.ts` (`ScheduleSource`/`ScheduleDraft`,
  `getScheduleDraft`, `validateScheduleDraft`, `buildScheduleCreateFields`,
  `buildScheduleUpdate`, `scheduleUpdateRequiresAllScope`). Шторка
  редактирования — `useUpdateTaskDue`: выбирает `updateTask` или
  `updateTaskOccurrence`, передаёт `scope` (`this`/`all`; изменение
  `repeat` у экземпляра серии всегда `all`, у разовой задачи `scope` не
  передаётся), без оптимистичного обновления; успех
  инвалидирует детальный ключ, `["tasks"]` и `["projects"]`, ошибка даёт
  error haptic, `404` инвалидирует детали. Остановка повторения
  (`repeat: null` + `scope=all`) показывает toast «Повторение
  остановлено».
- Идентификация задач — `app/lib/tasks/task-target.ts`:
  `TaskTarget` (`task`/`occurrence`), `taskKey` (`task:42` /
  `occurrence:7:2026-11-06`), `taskPath` (`/tasks/42` /
  `/tasks/series/7/occurrences/2026-11-06`), `taskDetailQueryKey`,
  `parseTaskIdTarget`/`parseOccurrenceTarget`. Детальный ключ persisted —
  `["tasks","detail",id]`, виртуального —
  `["tasks","detail","occurrence",seriesId,date]`; `id = null` никогда не
  попадает в `/tasks/:id`.
- Завершение задач — `task-completion.ts`/`completion-cache.ts`: persisted
  — `POST /tasks/{id}/complete|uncomplete`, виртуальный —
  `POST occurrence/complete` (идемпотентно), optimistic ставит
  `completed_at`, после ответа строка/детали заменяются persisted-версией
  по `taskKey` с fallback на `(series_id, occurrence_on)`; снятие
  завершения виртуального невозможно до материализации. `onSettled`
  инвалидирует `["tasks"]` и `["projects"]`.
- Поиск и infinite-запрос — локальный паттерн `app/hooks/use-search-tasks.ts`:
  `useInfiniteQuery` с `initialPageParam: null`, `getNextPageParam`
  (`lastPage.next_cursor ?? undefined`), `placeholderData: keepPreviousData`
  и ключом `searchTasksQueryKey` (`filters.date ?? "all"`, таймзона, текст,
  fingerprint); размер страницы — `SEARCH_PAGE_SIZE = 30`. `fetchNextPage`
  вызывать только через `shouldLoadNextPage` (`hasNextPage &&
  !isFetchingNextPage && !isFetchNextPageError && !isPlaceholderData`).
  Исключение — кнопка «Повторить» в ошибке следующей страницы вызывает
  `fetchNextPage` напрямую: при `isFetchNextPageError` `shouldLoadNextPage`
  возвращает `false`. `isPlaceholderData` блокирует курсор старого запроса. Страницы
  склеиваются (`flattenSearchTasks`), страничные оптимистичные адаптеры
  завершения обходят все страницы (`findSearchTask`,
  `applySearchTaskCompletionToPages`, `replaceSearchTaskInPages`). Паттерн
  локализован в поиске и не выносится в глобальный провайдер.
- Поиск — `TaskListQuery.recurrence: "all"|"recurring"|"one_off"` и
  `repeat_period` (только клиент, без UI); `SearchRecurrenceFilter` и
  `searchFiltersFingerprint` используют новые значения, старые
  `regular`/`periodic` не отправляются.
- Auth-слой — `app/lib/auth/` (`token-store`, `auth-api`, `bootstrap-auth`,
  `auth-events`, `failure`, `timeouts`) и `app/providers/auth-provider.tsx`. `AuthGate`
  в `app/routes/_app.tsx` оборачивает `Outlet`.
- Auth flow: при старте — `POST /auth/telegram` с сырым `initData` и
  `bot_api_version` из `Telegram.WebApp.version` (поле опускается, если версия
  пустая), если `initData` есть (при `401` — `POST /auth/refresh`), иначе
  сразу `POST /auth/refresh`.
  При успешном login пользователь берётся из ответа login; `GET /auth/me`
  выполняется только после refresh. При `401` клиент один раз обновляет
  access через `/auth/refresh` и повторяет запрос; если refresh вернул `401`
  — один раз логинится через `initData` и повторяет; если refresh завершился
  сетевой ошибкой или `5xx` — `connection-error` без login-fallback; если
  refresh вернул `403`, `422` или другой не-`401` 4xx — `reauth-required`;
  если после повторов снова `401` — `reauth-required`. Refresh и login —
  single-flight.
- Bootstrap ограничен по времени: `AUTH_BOOTSTRAP_BUDGET_MS = 10000` от
  mount `AuthProvider`; ожидание Telegram — не более
  `AUTH_TELEGRAM_INIT_TIMEOUT_MS = 4000`, затем bootstrap идёт по
  refresh-пути с остатком бюджета. Каждый HTTP-запрос ограничен
  `HTTP_REQUEST_TIMEOUT_MS = 10000` (во время bootstrap — не больше
  остатка бюджета).
- Таймаут-ошибка (`ApiNetworkError("Request timed out")`) не является
  `AbortError` и классифицируется как `connection-error/network`; при
  исчерпании бюджета — `connection-error` с «Повторить» без очистки
  сессии, пользователя и кэша React Query.
- Access token хранится только в памяти (`app/lib/auth/token-store.ts`);
  refresh token — HttpOnly cookie, выставляемая backend (`credentials:
  "include"`). Запрещено хранить access/refresh/`initData` в
  `localStorage`, `sessionStorage`, `indexedDB`, CloudStorage или
  SecureStorage и логировать их. `useAuth()` не отдаёт токены.
