# AGENTS.md

Инженерные правила и актуальное состояние `frontend/` для coding-агентов.
Продуктовые детали не выдумывать: backend уже реализует auth API
(`/api/v1/auth`), frontend использует его; остальные сценарии — только по
спекам в `docs/specs/`.

## 1. Как пользоваться

Этот файл — роутер и набор инвариантов. Детали лежат в `docs/agents/`;
читай только файл по теме задачи.

| Тема | Файл |
| --- | --- |
| Маршруты, структура, error boundaries | `docs/agents/structure.md` |
| Провайдеры, React Query, Zustand, формы, API, auth | `docs/agents/data-and-state.md` |
| Быстрое создание задачи | `docs/agents/features/quick-add.md` |
| Экран «Задачи на сегодня» (`/tasks`) | `docs/agents/features/today-tasks.md` |
| Экран «Поиск задач» и фильтры (`/tasks/search`) | `docs/agents/features/search.md` |
| Детали задачи и шторка срока (`/tasks/:id`) | `docs/agents/features/task-detail.md` |
| Автоматические напоминания (`/tasks/:id/reminders`) | `docs/agents/features/reminders.md` |
| Приоритет задачи (`/tasks/:id/priority`) | `docs/agents/features/task-priority.md` |
| Проект задачи (`/tasks/:id/project`) | `docs/agents/features/task-project.md` |
| Метки задачи (`/tasks/:id/labels`) | `docs/agents/features/task-labels.md` |
| Проекты: список, создание и архив (`/tasks/projects`, `/tasks/projects/new`, `/tasks/projects/archive`) | `docs/agents/features/projects.md` |
| Telegram Mini App | `docs/agents/telegram.md` |
| UI, токены, общие примитивы | `docs/agents/ui.md` |
| Ручные проверки перед завершением | `docs/agents/qa.md` |

Перед изменением экрана прочитай его файл; перед завершением — относящийся
к изменению раздел `docs/agents/qa.md`. При изменении поведения обновляй
соответствующий файл в `docs/agents/`.

### Быстрая карта

- `app/routes.ts` — маршруты; `app/routes/_app.tsx` — `AppShell > AuthGate > Outlet`. Экраны задач: `/tasks`, `/tasks/search`, `/tasks/projects`, `/tasks/projects/new`, `/tasks/projects/archive`, `/tasks/:id`, `/tasks/:id/reminders`, `/tasks/:id/priority`, `/tasks/:id/project`, `/tasks/:id/labels`.
- `app/providers/` — QueryClient, Telegram, Auth.
- `app/lib/` — api, auth, colors, tasks, errors, projects, labels, telegram, voice.
- `app/lib/colors/` — `GET /color-palette`, ключ `["colors"]`, общий `color-picker.ts` (состояния палитры и выбор первого цвета).
- `app/lib/projects/` — `GET /projects?limit=100&include_archived=true` для обзора (`["projects","overview"]`), список `GET /projects?limit=100` (`["projects"]`), `POST /projects` (`createProject`), архив/восстановление/удаление, модель создания в `project-create.ts`, помощники обзора в `project-overview.ts`, иконки и тосты.
- `app/components/` — auth, errors, home, layout, tasks (`detail`, `labels`, `priority`, `project`, `projects`, `quick-add`, `reminders`, `search`, `today`), ui, voice.
- `app/components/tasks/labels/` — экран выбора меток и создание: `create-label-sheet`, `create-label-form`, `label-color-step`.
- `app/components/tasks/projects/` — экраны списка, создания и архива: статистика, карточки, меню действий, модалка удаления, форма создания (`project-create-view`, `project-create-form`, `project-color-grid`, `project-icon-grid`), скелетоны и ошибки.
- `app/hooks/` — данные экранов, завершение задач, PATCH срока/приоритета/проекта/меток/напоминаний, архивация/удаление/создание проектов, навигация, BackButton, включая `use-archive-project.ts`, `use-create-project.ts`, `use-delete-project.ts`, `use-project-delete-flow.ts`, `use-create-label.ts`, `use-update-task-priority.ts`, `use-update-task-project.ts` и `use-update-task-labels.ts`.
- `app/hooks/use-create-label.ts` — `POST /labels`, кэш `["labels"]`.
- `app/hooks/use-create-project.ts` — `POST /projects`, вставка в `["projects"]` и `["projects","overview"]`, инвалидация `["projects"]`.

## 2. Стек и запуск

- React Router 8 в Framework Mode, SSR включён (`react-router.config.ts`, `ssr: true`).
- React 19, TypeScript 5.9 (`strict: true`), Vite 8, Tailwind CSS 4.
- Данные: `@tanstack/react-query` 5, `zustand` 5, `react-hook-form` 7, `zod` 4.
- Менеджер пакетов — npm; lock-файл `package-lock.json` не удалять и не пересоздавать без причины.
- Шаблоны и текущая архитектура описаны в `docs/agents/`; не мигрировать на SPA, Next.js или другую библиотеку без явного решения.

```bash
npm run dev         # dev-сервер, http://localhost:5173
npm run build       # production-сборка в build/
npm start           # запуск собранного SSR-сервера, по умолчанию :3000
npm run typecheck   # react-router typegen && tsc
npm test            # Vitest, однократный прогон
npm run test:watch  # Vitest в watch-режиме
```

- Для локальной авторизации backend должен работать на `http://127.0.0.1:8000`:
  Vite проксирует `/api`, сохраняет путь `/api/v1/...` и переписывает `Origin`
  на `http://127.0.0.1:8000` (backend проверяет Origin на auth-маршрутах).
- Docker: multi-stage `Dockerfile`, production-образ запускает `npm run start`.
- Тесты — Vitest (`npm test`, `npm run test:watch`), файлы `app/**/*.test.ts`.
  Линтер пока не настроен: не выдумывать `npm run lint`.

## 3. Ключевые инварианты

- Маршруты добавлять в `app/routes.ts`. Новые экраны по умолчанию вкладывать в `layout("routes/_app.tsx", [...])`.
- Route-модули используют типы из `./+types/<route>`; файлы в `.react-router/types/` не редактировать.
- Файлы — `kebab-case`, экспортируемые компоненты — `PascalCase`; алиас `~/*` указывает на `app/*`.
- `default export` обязателен только для route-модулей; остальное экспортировать именованно.
- `root.tsx` и `routes/_app.tsx` рендерят общий `AppErrorBoundary`. Unmatched URL — корневой boundary с HTTP `404`, без catch-all route. 404/429/5xx — только через route error boundaries; `ApiError` в loader/action бросать через `throwAppError`.
- `root.tsx` оборачивает приложение в `AppProviders`; `QueryClient` создаётся через `useState`. Данные маршрута — loader/action, клиентские запросы — React Query; Node-код — в `*.server.ts`.
- Zustand — только для клиентского UI-состояния; формы — `react-hook-form` + `zod`, без ручного дублирования валидации.
- Все запросы — через `apiRequest` / `requestJson` из `app/lib/api/`, не разбрасывать `fetch`. База — `VITE_API_BASE_URL` (по умолчанию `/api/v1`), ошибки — `ApiError` / `ApiNetworkError`.
- `AuthGate` в `app/routes/_app.tsx` оборачивает `Outlet`. Access token — только в памяти; refresh token — HttpOnly cookie. Не хранить access/refresh/`initData` в браузерных или Telegram-хранилищах и не логировать их; `useAuth()` не отдаёт токены.
- Приоритет задачи: выбор варианта на `/tasks/:id/priority` сразу отправляет `PATCH { priority }`, оптимистично обновляет `["tasks","detail",id]` и возвращает на детали; выбор текущего приоритета `PATCH` не отправляет, только возвращает. Не-`404` ошибка откатывает кэш и показывает toast «Не удалось изменить приоритет. Попробуйте ещё раз.»; `404` инвалидирует детали, и маршрут показывает «Задача не найдена».
- Проект задачи: выбор на `/tasks/:id/project` сразу отправляет `PATCH { project_id }` (включая `null`), оптимистично обновляет `["tasks","detail",id]` и возвращает на детали; выбор текущего проекта `PATCH` не отправляет. Ошибка любого статуса откатывает кэш и показывает toast «Не удалось изменить проект. Попробуйте ещё раз.»; при `404` дополнительно инвалидируются детали и `["projects"]`; `onSettled` инвалидирует детали, `["tasks"]`, `["task-series"]` и `["projects"]`.
- Метки задачи: каждое нажатие на `/tasks/:id/labels` сразу отправляет `PATCH { label_ids }` с полным новым набором (полная замена, `[]` — очистка), остаётся на странице и оптимистично обновляет `["tasks","detail",id]`; мутации сериализуются через `scope: "task-labels"`; ошибка любого статуса откатывает кэш, вызывает error haptic и показывает toast «Не удалось изменить метки. Попробуйте ещё раз.», при `404` дополнительно инвалидируются детали и `["labels"]`; лимит — 100 меток, лишнее нажатие игнорируется; строка «Метки» на деталях открывает страницу; кнопка «Создать метку» открывает `CreateLabelSheet`: форма — название 1…60 после trim и цвет из `GET /color-palette`; `POST /labels` с `{ name, color_id }`, `409` показывается ошибкой поля; успех инвалидирует `["labels"]`, не меняет задачу и не отправляет `PATCH`; созданная метка не назначается задаче автоматически.
- Проекты: сегмент «Проекты» включён и ведёт на `/tasks/projects`; `/tasks/projects` — верхнеуровневый экран без нативной BackButton, `/tasks/projects/new` и `/tasks/projects/archive` — с нативной BackButton (fallback `/tasks/projects`); на всех экранах сегмента активна нижняя вкладка «Задачи», FAB нет. Обзор — один запрос `GET /projects?limit=100&include_archived=true` с ключом `["projects","overview"]`; существующий `["projects"]` (`GET /projects?limit=100`) не меняется. Статистика списка — активные проекты и сумма `remaining`; архива — активные проекты и сумма `completed` (при пустом архиве блок скрыт). Архивация/восстановление/удаление оптимистично меняют `["projects","overview"]`; не-`404` ошибка откатывает кэш, вызывает error haptic и (кроме удаления) toast; `404` не откатывает кэш и не даёт error-toast (удаление при `404` закрывает модалку с success haptic и toast «Проект удалён»); `onSettled` инвалидирует `["projects"]`, `["tasks"]`, `["task-series"]`. Создание проекта подключено: кнопка «Создать проект» на `/tasks/projects` ведёт на `/tasks/projects/new`; форма отправляет `POST /projects` (`{ name, description, color_id, icon }`), при успехе — replace-переход на `/tasks/projects`, toast «Проект создан», вставка проекта в `["projects"]` и `["projects","overview"]` (если кэш есть) и инвалидация `["projects"]`; `["tasks"]` и `["task-series"]` не трогаются. Редактирование проекта по-прежнему не подключено (`aria-disabled`).
- SSR не отключать. `telegram-web-app.js` — в `<head>` в `root.tsx` до `Meta`, `Links` и app-скриптов, не переносить в `<body>` и не подключать лениво.
- С Telegram работать только через `useTelegram()` и helpers из `app/lib/telegram/`, не через `window.Telegram`. Новые API гейтить через `supportsVersion`; `initDataUnsafe` — только для отображения, для авторизации отправлять сырой `initData`. Пустой `initData` допустим (refresh-cookie).
- Безопасные зоны — через `AppShell` и `--app-inset-*`; нижние панели — от `viewportStableHeight`, не от `viewportHeight`. Клавиатура в нижних шторках не меняет высоту и позицию панели.
- UI — только Tailwind CSS 4. Палитра `app-*` — для главного экрана, быстрого создания, деталей, поиска и проектов; `tg-*` — для Telegram chrome. Не хардкодить цвета и не использовать `dark:` для темы. Примитивы — в `app/components/ui/`, классы — через `cn()`. Каркас — `max-w-md`.
- TypeScript strict: избегать `any`, типы импортировать через `import type` (`verbatimModuleSyntax`). Не обращаться к `window`/`document` на верхнем уровне модулей.
- Не добавлять зависимости без необходимости. Секреты и `BOT_TOKEN` не должны попадать в клиентский бандл, `VITE_*` и репозиторий.
- Продуктовые сценарии не выдумывать: внешний вид главного экрана зафиксирован в `docs/specs/2026-11-02-home-dashboard/spec.md`, остальные экраны — только по существующим спекам.
- Текущие пробелы: линтер не настроен, e2e/браузерных тестов нет, ручные проверки в Telegram обязательны. Не описывать их как автоматизированные.
- Новые тесты — Vitest (среда `node`), `*.test.ts` рядом с модулем; следовать TDD. Компоненты рендерятся через `renderToStaticMarkup`; jsdom и Testing Library не использовать, мутации проверять через фабрики опций с реальным `QueryClient`.

## 4. Проверка перед завершением

```bash
npm test
npm run typecheck
npm run build
```

- `npm test` обязателен перед завершением.
- Для изменений создания проекта обязательны `npm test`, `npm run typecheck` и `npm run build`; ручные проверки — раздел «`/tasks/projects/new`» в `docs/agents/qa.md`.
- Для UI-изменений дополнительно проверить SSR-ответ; для error-экранов — `curl -i http://localhost:3000/does-not-exist`. Для `/tasks/projects/new` SSR отдаёт только скелетон и публичный `meta` (`curl -s http://localhost:3000/tasks/projects/new`), без формы, полей и палитры.
- Полный чеклист ручных проверок по экранам — `docs/agents/qa.md` (для списка, создания и архива проектов — разделы «`/tasks/projects`», «`/tasks/projects/new`» и «`/tasks/projects/archive`», для выбора проекта — раздел «`/tasks/:id/project`», для выбора меток — раздел «`/tasks/:id/labels`»).

<!-- CODEGRAPH_START -->
## CodeGraph

In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find/rtk grep or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, skip CodeGraph entirely — indexing is the user's decision.
<!-- CODEGRAPH_END -->
