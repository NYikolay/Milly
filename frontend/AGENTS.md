# AGENTS.md

Инженерные правила и актуальное состояние `frontend/` для coding-агентов.
Продуктовые детали не выдумывать: backend уже реализует auth API
(`/api/v1/auth`), frontend использует его; остальные сценарии — только по
спекам в `docs/specs/`.

## 1. Как пользоваться

Этот файл — роутер и набор инвариантов. Детали лежат в `docs/agents/`;
читай только файл по теме задачи.

| Тема                                                                                                                                                | Файл                                      |
| --------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| Маршруты, структура, error boundaries                                                                                                               | `docs/agents/structure.md`                |
| Провайдеры, React Query, Zustand, формы, API, auth                                                                                                  | `docs/agents/data-and-state.md`           |
| Быстрое создание задачи                                                                                                                             | `docs/agents/features/quick-add.md`       |
| Экран «Задачи на сегодня» (`/tasks`)                                                                                                                | `docs/agents/features/today-tasks.md`     |
| Экран «Поиск задач» и фильтры (`/tasks/search`)                                                                                                     | `docs/agents/features/search.md`          |
| Детали задачи и шторка срока (`/tasks/:id`)                                                                                                         | `docs/agents/features/task-detail.md`     |
| Редактирование задачи (`/tasks/:id/edit`)                                                                                                           | `docs/agents/features/task-edit.md`       |
| Дата, время, повтор, дедлайн, области изменения и occurrence                                                                                        | `docs/agents/features/task-scheduling.md` |
| Автоматические напоминания (`/tasks/:id/reminders`)                                                                                                 | `docs/agents/features/reminders.md`       |
| Приоритет задачи (`/tasks/:id/priority`)                                                                                                            | `docs/agents/features/task-priority.md`   |
| Проект задачи (`/tasks/:id/project`)                                                                                                                | `docs/agents/features/task-project.md`    |
| Метки задачи (`/tasks/:id/labels`)                                                                                                                  | `docs/agents/features/task-labels.md`     |
| Проекты: список, создание, редактирование и архив (`/tasks/projects`, `/tasks/projects/new`, `/tasks/projects/:id/edit`, `/tasks/projects/archive`) | `docs/agents/features/projects.md`        |
| Редактирование проекта (`/tasks/projects/:id/edit`) — краткий роутер                                                                                | `docs/agents/features/project-edit.md`    |
| Свайп от левого края для возврата (`/tasks/:id` и другие вложенные экраны)                                                                          | `docs/agents/features/swipe-back.md`      |
| Telegram Mini App                                                                                                                                   | `docs/agents/telegram.md`                 |
| Telegram-виджет напоминания                                                                                                                         | `docs/agents/features/reminder-widget.md` |
| UI, токены, общие примитивы                                                                                                                         | `docs/agents/ui.md`                       |
| Ручные проверки перед завершением                                                                                                                   | `docs/agents/qa.md`                       |

Перед изменением экрана прочитай его файл; перед завершением — относящийся
к изменению раздел `docs/agents/qa.md`. При изменении поведения обновляй
соответствующий файл в `docs/agents/`.

### Быстрая карта

- `app/routes.ts` — маршруты; `app/routes/_app.tsx` — `AppShell > AuthGate > SwipeBackLayer > Outlet`. Экраны задач: `/tasks`, `/tasks/search`, `/tasks/projects`, `/tasks/projects/new`, `/tasks/projects/:id/edit`, `/tasks/projects/archive`, `/tasks/:id`, `/tasks/:id/edit`, `/tasks/:id/reminders`, `/tasks/:id/priority`, `/tasks/:id/project`, `/tasks/:id/labels`; виртуальные экземпляры — `/tasks/series/:seriesId/occurrences/:occurrenceOn` и вложенные `/edit`, `/reminders`, `/priority`, `/project`, `/labels`.
- `app/providers/` — QueryClient, Telegram, Auth.
- `app/lib/` — api, auth, colors, tasks, errors, projects, labels, telegram, ui (`focus-scroll.ts` — прокрутка к сфокусированному элементу, `keyboard-motion.ts` — анимация клавиатуры, `popover-position.ts` — позиционирование меню, `swipe-back.ts` — свайп-возврат, `viewport-metrics.ts` — метрики viewport), voice.
- `app/lib/tasks/` — `repeat.ts` (`TaskRepeat`, пресеты, summary, подсказки), `schedule.ts` (`ScheduleDraft`, валидация, payload создания/PATCH), `task-target.ts` (`TaskTarget`, `taskKey`, `taskPath`, occurrence-ключи), `tasks-api.ts` (CRUD, scope, occurrence), `task-completion.ts`, `task-detail-cache.ts`, `task-edit.ts`, `search-filters.ts`, `search-day-groups.ts` (`SearchTaskDayGroup`, `SEARCH_DAY_PREVIEW_LIMIT`, группировка по `due_date`), `search-pagination.ts` (`shouldLoadNextPage`), `search-tasks-cache.ts` (страничные адаптеры поиска), `quick-calendar.ts` (диапазон `сегодня + 90`, anchor подписи месяца, правый fade).
- `app/lib/colors/` — `GET /color-palette`, ключ `["colors"]`, общий `color-picker.ts` (состояния палитры и выбор первого цвета).
- `app/lib/projects/` — `GET /projects?limit=100&include_archived=true` для обзора (`["projects","overview"]`), список `GET /projects?limit=100` (`["projects"]`), `POST /projects` (`createProject`), `GET/PATCH /projects/{id}` (`fetchProject`, `updateProject`, ключ `["projects","detail",id]` через `projectDetailQueryOptions`), архив/восстановление/удаление, модели создания/обновления в `project-create.ts`/`project-update.ts`, помощники обзора в `project-overview.ts`, поиск по имени `project-search.ts`, иконки и тосты.
- `app/components/` — auth, errors, home, layout, tasks (`detail`, `labels`, `priority`, `project`, `projects`, `quick-add`, `reminders`, `schedule`, `search`, `today`), ui, voice.
- `app/components/layout/` — `swipe-back-layer.tsx` (pointer-жест от левого края, motion values, навигация) и `swipe-back-indicator.tsx` (круглая плашка со стрелкой).
- `app/components/tasks/schedule/` — общий `ScheduleStep` (all-day, дата/время, повтор, дедлайн), `RepeatMenu`, `RepeatSettingsStep`, `SeriesScopeSelector`.
- `app/components/tasks/labels/` — экран выбора меток и создание: `create-label-sheet`, `create-label-form`, `label-color-step`.
- `app/components/tasks/projects/` — экраны списка, создания, редактирования и архива: статистика, карточки, меню действий, модалка удаления, FAB создания (`create-project-fab`), форма создания/редактирования (`project-create-view`, `project-create-form`, `project-color-grid`, `project-icon-grid`), скелетоны и ошибки.
- `app/hooks/` — данные экранов, завершение задач, PATCH расписания/приоритета/проекта/меток/напоминаний, редактирование названия/описания задачи, архивация/удаление/создание/редактирование проектов, навигация, BackButton, включая `use-archive-project.ts`, `use-create-project.ts`, `use-update-project.ts`, `use-update-task-content.ts`, `use-update-task-due.ts`, `use-delete-project.ts`, `use-project-delete-flow.ts`, `use-create-label.ts`, `use-update-task-priority.ts`, `use-update-task-project.ts`, `use-update-task-labels.ts` и `use-infinite-scroll.ts`.
- `app/hooks/use-create-label.ts` — `POST /labels`, кэш `["labels"]`.
- `app/hooks/use-create-project.ts` — `POST /projects`, вставка в `["projects"]` и `["projects","overview"]`, инвалидация `["projects"]`.
- `app/hooks/use-update-project.ts` — `PATCH /projects/{id}`, обновление `["projects","detail",id]`, вставка в `["projects"]`/`["projects","overview"]`, инвалидация `["projects"]`, toast «Проект изменён».
- `reminder-widget.html` — автономный read-only виджет in-message напоминания (не Mini App, не входит в сборку Vite, работает через `window.TelegramWidget`). Источник истины; копии — `backend/static/reminder-widget.html` и `bot/static/reminder-widget.html` (byte-identical после синхронизации). Плейсхолдеры backend-иконок: `<!--MILLY_PROJECT_ICON-->`, `<!--MILLY_LABEL_ICON-->`, `<!--MILLY_PRIORITY_ICON-->`. Контракт, лимиты и ответственность backend — в `docs/agents/features/reminder-widget.md`.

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
- Расписание и повтор: общая шторка `ScheduleStep` в `TaskDueSheet`/`QuickAddDetailSheet`; «Весь день» отправляет `due_time: null`; повтор — «Не повторяется», пресеты и «Настроить...» (`interval` 1..99, `end` never/after_count/until, `until >= due_date`); дедлайн только у разовой задачи и очищается при включении повтора; `buildScheduleUpdate` отправляет только изменённые поля. Изменение `repeat` у экземпляра серии всегда идёт со `scope=all`, у разовой задачи — без `scope`, дата/время/all-day экземпляра серии — по `SeriesScopeSelector` («Эта задача» по умолчанию); остановка повторения — подтверждение «Остановить повторение?», `repeat: null` + `scope=all` и toast «Повторение остановлено»; `recurrence_locked` запрещает повтор. Удаление серии — `DeleteTaskScopeSheet` (`this`/`this_and_following`/`all`, `404` считается успехом, toast «Задача удалена»/«Задачи удалены»). Виртуальные `id = null` открываются по occurrence-маршрутам; `taskKey`/`taskPath` ведут списки, завершение — `POST occurrence/complete`, ключ — `["tasks","detail","occurrence",seriesId,date]`; `["task-series"]` не используется.
- Быстрое создание: единственный запрос — `POST /tasks`; `repeat` уходит вместе с `due_date`/`due_time`/`all_day`/`timezone`, `due_time = null` для all-day, `deadline_at` — только при `deadlineEnabled && repeat === null`; чип даты показывает «Весь день»-вариант без времени и `repeat.svg` при повторе; `POST /task-series` не вызывается.
- Поиск задач: default `date = null` = все дни — `GET /tasks` без `date` возвращает `[сегодня, сегодня + 90]` в часовом поясе пользователя; конкретная дата (включая сегодня и прошедшую) — активный фильтр `date=YYYY-MM-DD`, `resolveFilterDate`/`normalizeFilterDate` удалены. `SEARCH_PAGE_SIZE = 30`; `useSearchTasksData` — `useInfiniteQuery` (`initialPageParam: null`, `next_cursor`, `keepPreviousData`), ключ даты — `filters.date ?? "all"`; `next_cursor` больше не игнорируется, `shouldLoadNextPage` запрещает `fetchNextPage` при `isPlaceholderData`/ошибке/загрузке; исключение — кнопка «Повторить» в ошибке следующей страницы вызывает `fetchNextPage` напрямую, так как при `isFetchNextPageError` `shouldLoadNextPage` возвращает `false`. Страницы склеиваются, клиентски фильтруются (метки/статус) и группируются по `due_date` (`search-day-groups.ts`), день на границе страниц — одна группа; в дне максимум 4 задачи (`SEARCH_DAY_PREVIEW_LIMIT`), «Посмотреть все (N)» — справа от заголовка дня, «Свернуть» — внизу карточки с отступом `15px`, раскрытие/сворачивание — `Collapsible` (`220ms`, `easeOut`), блоки дней разделены `gap-[15px]`, раскрытые даты — локальный `Set`; пустая карточка только после `next_cursor === null`. `recurrence` — `all|recurring|one_off` («Повторяющиеся»/«Разовые»), старые `regular/periodic` не отправляются; `repeat_period` есть только в API-клиенте; строки используют `taskKey`/`taskPath`, виртуальные открываются по occurrence-маршруту. Быстрый календарь — лента от сегодня на 90 дней, подпись месяца по первой видимой плашке, повторный тап снимает дату; дата не входит в бейдж «Все фильтры» (0…5), отдельного чипа даты нет, заголовки дней — «Задачи на DD.MM.YYYY».
- Приоритет задачи: выбор варианта на `/tasks/:id/priority` сразу отправляет `PATCH { priority }` с выбранной областью (`SeriesScopeSelector`, для серии по умолчанию «Эта задача»), оптимистично обновляет детальный ключ и возвращает на детали; выбор текущего приоритета `PATCH` не отправляет, только возвращает. Не-`404` ошибка откатывает кэш и показывает toast «Не удалось изменить приоритет. Попробуйте ещё раз.»; `404` инвалидирует детали, и маршрут показывает «Задача не найдена».
- Проект задачи: выбор на `/tasks/:id/project` сразу отправляет `PATCH { project_id }` (включая `null`), оптимистично обновляет детальный ключ и возвращает на детали; выбор текущего проекта `PATCH` не отправляет. Для серии проект меняется только у всех задач: селектора нет, под карточкой видна подпись «Проект будет изменён для всех регулярных задач серии.», запрос уходит со `scope=all`. Ошибка любого статуса откатывает кэш и показывает toast «Не удалось изменить проект. Попробуйте ещё раз.»; при `404` дополнительно инвалидируются детали и `["projects"]`; `onSettled` инвалидирует детали, `["tasks"]` и `["projects"]`.
- Метки задачи: каждое нажатие на `/tasks/:id/labels` сразу отправляет `PATCH { label_ids }` с полным новым набором (полная замена, `[]` — очистка) и выбранной областью (`SeriesScopeSelector`, по умолчанию «Эта задача»), остаётся на странице и оптимистично обновляет детальный ключ; мутации сериализуются через `scope: "task-labels"`; ошибка любого статуса откатывает кэш, вызывает error haptic и показывает toast «Не удалось изменить метки. Попробуйте ещё раз.», при `404` дополнительно инвалидируются детали и `["labels"]`; лимит — 100 меток, лишнее нажатие игнорируется; строка «Метки» на деталях открывает страницу; кнопка «Создать метку» открывает `CreateLabelSheet`: форма — название 1…60 после trim и цвет из `GET /color-palette`; `POST /labels` с `{ name, color_id }`, `409` показывается ошибкой поля; успех инвалидирует `["labels"]`, не меняет задачу и не отправляет `PATCH`; созданная метка не назначается задаче автоматически.
- Детали и редактирование задачи: ведущая иконка «Метки» на `/tasks/:id` — `tag-raw.svg`; карточка свойств содержит «Срок» и условные неинтерактивные строки «Повтор»/«Дедлайн», затем «Напоминание», «Приоритет», «Метки», «Проект» и последнюю строку «Изменить название и описание задачи» (`edit.svg`, без шеврона), ведущую на `/tasks/:id/edit`. На `/tasks/:id/edit` те же оболочка/BackButton и контент деталей (условные строки сохраняются, завершение, удаление, шторка срока), сверху поля названия (1…120 после trim) и описания (до 5000), внизу `SeriesScopeSelector` для серии и «Сохранить»; `PATCH /tasks/{id}` отправляет только `title`/`description` (пустое описание — `null`) и `scope` для серии, успех обновляет детали и инвалидирует `["tasks"]` (не `["projects"]`), даёт success haptic и возвращает назад; ошибка остаётся на экране, `404` инвалидирует детали; удаление с экрана редактирования ведёт на `/tasks` с replace, для серии — через `DeleteTaskScopeSheet`.
- Проекты: сегмент «Проекты» включён и ведёт на `/tasks/projects`; `/tasks/projects` — верхнеуровневый экран без нативной BackButton, `/tasks/projects/new`, `/tasks/projects/:id/edit` и `/tasks/projects/archive` — с нативной BackButton (fallback `/tasks/projects`); на всех экранах сегмента активна нижняя вкладка «Задачи»; на `/tasks/projects` — FAB `CreateProjectFab` (создание), на архиве, создании и редактировании FAB нет. Обзор — один запрос `GET /projects?limit=100&include_archived=true` с ключом `["projects","overview"]`; существующий `["projects"]` (`GET /projects?limit=100`) не меняется. Статистика списка — активные проекты и сумма `remaining`; архива — активные проекты и сумма `completed` (при пустом архиве блок скрыт). Архивация/восстановление/удаление оптимистично меняют `["projects","overview"]`; не-`404` ошибка откатывает кэш, вызывает error haptic и (кроме удаления) toast; `404` не откатывает кэш и не даёт error-toast (удаление при `404` закрывает модалку с success haptic и toast «Проект удалён»); `onSettled` инвалидирует `["projects"]` и `["tasks"]`. Создание проекта — FAB «Создать проект» на `/tasks/projects` ведёт на `/tasks/projects/new`, контент списка использует `CONTENT_BOTTOM_PADDING_WITH_FAB`; форма отправляет `POST /projects` (`{ name, description, color_id, icon }`), при успехе — replace-переход на `/tasks/projects`, toast «Проект создан», вставка проекта в `["projects"]` и `["projects","overview"]` (если кэш есть) и инвалидация `["projects"]`; `["tasks"]` не трогаются. Редактирование проекта подключено: пункт «Редактировать» активен в меню активной и архивной карточки и ведёт на `/tasks/projects/:id/edit`; экран использует `GET /projects/{id}` (`["projects","detail",id]`, initialData из кэшей), предзаполняет форму создания и отправляет `PATCH /projects/{id}` со всеми четырьмя полями; успех обновляет детальный ключ, вставляет проект в `["projects"]` и `["projects","overview"]` (если кэш есть), инвалидирует `["projects"]`, даёт success haptic/toast «Проект изменён» и возвращает по истории (fallback `/tasks/projects`), `["tasks"]` не трогает; `409` — ошибка поля названия, `404` инвалидирует детали и `["projects"]`.
- SSR не отключать. `telegram-web-app.js` — в `<head>` в `root.tsx` до `Meta`, `Links` и app-скриптов, не переносить в `<body>` и не подключать лениво.
- С Telegram работать только через `useTelegram()` и helpers из `app/lib/telegram/`, не через `window.Telegram`. Новые API гейтить через `supportsVersion`; `initDataUnsafe` — только для отображения, для авторизации отправлять сырой `initData`. Пустой `initData` допустим (refresh-cookie).
- Виджет напоминания `reminder-widget.html` — не Mini App: никаких сетевых запросов, внешних ассетов, зависимостей и сборки; состояние приходит через `window.TelegramWidget` (`chat_data`/`public_data`), не через `useTelegram()`/`initData`. Иконки подставляет backend в плейсхолдеры `<!--MILLY_*_ICON-->` (нормализованный inline SVG, без `xmlns`/`class`/`width`/`height` и прозрачного `M0 0h24v24H0z`); пользовательский текст — только `textContent` и не интерполируется в SVG. Лимиты Bot API: HTML 1…32768 байт UTF-8, ≤4096 после `zlib` level 9, без NUL; `chat_data`/`public_data` — ≤1024 байт каждое. Источник истины — frontend; копии backend/bot синхронизировать byte-identical.
- Безопасные зоны — через `AppShell` и `--app-inset-*`; нижние панели — от `viewportStableHeight`, не от `viewportHeight`. Клавиатура в нижних шторках не меняет высоту и позицию панели.
- Свайп от левого края для возврата работает только на вложенных экранах и только при `shouldGoBack` (`history.state.idx > 0`); на `/`, `/tasks`, `/tasks/search`, `/tasks/projects` его нет. Жест блокируется любым открытым `[role="dialog"][aria-modal="true"]`, `[role="listbox"]` или `[role="menu"]` — новые оверлеи обязаны иметь одну из этих ролей. Зона старта — 40px; после активации плашка липкая (отображаемый прогресс не ниже 0.7) и не гаснет до отпускания; отмена — обратный свайп `-16px`; при активации — `haptics.impact("light")`, на успешном возврате — `haptics.selection()`. Глобально на `html` — `touch-action: pan-y pinch-zoom` (иначе браузер отменяет pointer-жест через `pointercancel`), на iOS слой дополнительно вешает непассивный `touchmove`-страж с `preventDefault()` только для горизонтального/активного жеста; горизонтальные скроллеры — `touch-pan-x`. Контент во время жеста не двигается (анимируется только индикатор), навигация — один `navigate(-1)` на жест; новых зависимостей нет. Детали — `docs/agents/features/swipe-back.md`.
- UI — только Tailwind CSS 4. Палитра `app-*` — для главного экрана, быстрого создания, деталей, поиска и проектов; `tg-*` — для Telegram chrome. Тема следует `Telegram.WebApp.colorScheme` (в браузере — `prefers-color-scheme`); `data-app-theme` выставляется до гидратации; light-палитра — в `:root`, dark — в `:root[data-app-theme="dark"]`; `FORCED_APP_THEME` удалён. Не хардкодить цвета и не использовать `dark:` для темы. Примитивы — в `app/components/ui/`, классы — через `cn()`. Каркас — `max-w-md`.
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
- Для изменений создания/редактирования проекта обязательны `npm test`, `npm run typecheck` и `npm run build`; ручные проверки — разделы «`/tasks/projects/new`» и «`/tasks/projects/:id/edit`» в `docs/agents/qa.md`.
- Для UI-изменений дополнительно проверить SSR-ответ; для error-экранов — `curl -i http://localhost:3000/does-not-exist`. Для `/tasks/projects/new`, `/tasks/projects/:id/edit`, `/tasks/:id/edit` и occurrence-маршрутов SSR отдаёт только скелетон и публичный `meta` (`curl -s http://localhost:3000/tasks/projects/new`, `curl -s http://localhost:3000/tasks/projects/7/edit`, `curl -s http://localhost:3000/tasks/42/edit`, `curl -s http://localhost:3000/tasks/series/7/occurrences/2026-11-06`, `curl -s http://localhost:3000/tasks/series/7/occurrences/2026-11-06/edit`), без формы, полей, палитры, значений задачи/проекта, повтора и дедлайна.
- Полный чеклист ручных проверок по экранам — `docs/agents/qa.md` (для списка, создания, редактирования и архива проектов — разделы «`/tasks/projects`», «`/tasks/projects/new`», «`/tasks/projects/:id/edit`» и «`/tasks/projects/archive`», для деталей и редактирования задачи — «`/tasks/:id`» и «`/tasks/:id/edit`», для выбора проекта — раздел «`/tasks/:id/project`», для выбора меток — раздел «`/tasks/:id/labels`»).

<!-- CODEGRAPH_START -->

## CodeGraph

In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find/rtk grep or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, skip CodeGraph entirely — indexing is the user's decision.
<!-- CODEGRAPH_END -->
