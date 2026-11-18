# Проекты: список, создание, редактирование и архив (`/tasks/projects`, `/tasks/projects/new`, `/tasks/projects/:id/edit`, `/tasks/projects/archive`)

- Маршруты зарегистрированы в `app/routes.ts` внутри
  `layout("routes/_app.tsx", [...])` до `tasks/:id`; loader/action нет,
  данные загружаются React Query после `AuthGate`. `meta` списка —
  «Проекты — Milly» / «Проекты в Milly», создания — «Создание проекта —
  Milly» / «Создание проекта в Milly», редактирования — «Редактирование
  проекта — Milly» / «Редактирование проекта в Milly», архива — «Архив
  проектов — Milly» / «Архив проектов в Milly».
- Сегмент «Проекты» включён на всех экранах сегмента и ведёт на
  `/tasks/projects` (с создания, редактирования и архива — тоже на
  список). Нижняя навигация — вкладка «Задачи». На `/tasks/projects`
  показывается `CreateProjectFab` (раздел «Создание проекта»); на
  архиве, создании и редактировании FAB нет. Экраны прокручиваются
  вертикально: список использует
  `paddingBottom: CONTENT_BOTTOM_PADDING_WITH_FAB`, остальные —
  `CONTENT_BOTTOM_PADDING`.
- `/tasks/projects` — верхнеуровневый экран сегмента, нативной BackButton
  нет. На `/tasks/projects/new`, `/tasks/projects/:id/edit` и
  `/tasks/projects/archive` через `useTelegramBackButton` показана
  нативная `BackButton` (Bot API 6.1+), скрывается при размонтировании;
  возврат — `navigate(-1)` при `shouldGoBack(window.history.state)`, иначе
  `/tasks/projects`.

## Данные и статистика

- Обзор — `fetchProjectOverview` (`app/lib/projects/projects-api.ts`):
  `GET /projects?limit=100&include_archived=true`, массив `items`;
  `next_cursor` игнорируется, пагинации сверх 100 нет.
- Ключ обзора — `["projects","overview"]`
  (`projectsOverviewQueryOptions`). Существующий ключ `["projects"]` и
  `projectsQueryOptions` (`GET /projects?limit=100`) не меняются и
  используются выбором проекта задачи и быстрым созданием.
- `buildProjectOverview` (`app/lib/projects/project-overview.ts`) делит
  backend-порядок на `active` (`archived_at === null`) и `archived`
  (`archived_at !== null`). `stats.activeCount = active.length`,
  `stats.plannedTasks = Σ active.progress.remaining`,
  `stats.completedTasks = Σ archived.progress.completed`.
- Карточка: `getProjectCardSummary` — при `total === 0` подпись «Задач нет»
  и ширина `4px` (`progressMax = 1`); при `remaining === 0` — «Все задачи
  выполнены» и `100%`; иначе «N задача/задачи/задач осталось»; процент
  ограничен `0…100`, `progressValue` — `0…total`. Подпись прогресса —
  `getProjectProgressText`: `${completed} из ${total} выполнено`.
- Создание проекта подключено через FAB `CreateProjectFab` на
  `/tasks/projects` (раздел «Создание проекта»). Пункт «Редактировать» в
  меню карточки активен и ведёт на `/tasks/projects/{id}/edit` (раздел
  «Редактирование проекта»); на архиве доступен тот же переход.

## Список `/tasks/projects`

- Порядок непустого списка: сегменты → заголовок «Проекты» и подпись
  «Важное - по своим местам» → статистика → строка «Архив проектов» →
  секция «Мои проекты» с карточками.
- Порядок пустого списка: сегменты → заголовок и подпись → статистика
  `0 / 0` → строка «Архив проектов» со счётчиком → секция «Мои проекты» с
  пустой карточкой «Действующие проекты отсутствуют» (`🫠` декоративный).
  FAB «Создать проект» виден в обоих состояниях.
- Статистика списка показывается всегда: `activeCount`, подпись «активных
  проекта»; `plannedTasks`, подпись «задач в планах». Карточка —
  `rounded-[28px] bg-app-card p-[15px]`, подписи `13px`.
- Строка «Архив проектов» — `Link` на `/tasks/projects/archive`, с иконкой
  `archive.svg`, счётчиком `archived.length` и шевроном `18×18`;
  `rounded-[25px]`, заголовок `16px`/`leading-[21px]`, press-эффект
  `active:opacity-70`; показывается всегда, включая `0`, открытие вызывает
  selection haptic.
- При `active.length > 4` в заголовке секции видна кнопка
  «Посмотреть все (N)» (`aria-label="Посмотреть все проекты: N"`) — до
  раскрытия рендерятся первые четыре карточки. Нажатие раскрывает остальные
  в этой же сетке, ссылка исчезает; состояние локальное и сбрасывается при
  уходе с экрана. На архиве ссылки нет — показываются все архивные проекты.

## Карточки и меню

- Сетка — две колонки, `gap-x-[10px] gap-y-2`; карточка `h-[165px]`,
  `rounded-[28px] bg-app-card p-[15px]`, не является ссылкой/кнопкой.
- Верхняя строка: иконка проекта `25×25` через `getProjectIcon` в inline
  цвете `project.color.hex` (неизвестная иконка — `file.svg`) и кнопка «⋯»
  `18×18` с областью нажатия не меньше `36×36`; `aria-label` — «Действия с
  проектом «{name}»».
- Название — `16px` SemiBold/`leading-[19px]`, одна строка с `truncate`;
  подпись — `13px`, одна строка с `truncate`. Прогресс — `role="progressbar"`
  с `aria-label` «Прогресс проекта «{name}»»: трек `h-[5px] bg-app-track`,
  заполнение цвета `project.color.hex` (при `total === 0` — `4px`),
  подпись `12px`.
- Заголовок секции — `16px` SemiBold/`leading-[19px]`; пустая карточка —
  `h-[150px] rounded-[28px] bg-app-card p-[15px]`, emoji `50px`, текст
  `16px`, gap `6px`.
- Меню — поповер `177px`, `p-[15px]`, gap `12px`, радиус `25px`,
  `bg-app-card/60`, граница `app-stroke/50`, `backdrop-blur-[48px]`;
  появляется через `opacity`/`y` за 150ms ease-out, при
  `prefers-reduced-motion` без анимации (без `scale`, чтобы не менять
  измеренную позицию). Одновременно открыто не более одного. По умолчанию
  открывается справа-снизу от кнопки (по её правому краю), при нехватке
  места — над ней, координаты ограничены отступом `16px` от viewport.
  Закрывается по клику вне, Escape, скроллу, resize и повторному нажатию
  «⋯»; фокус переходит на первый пункт и возвращается на кнопку после
  закрытия. `role="menu"`, пункты — `role="menuitem"`.
- Активный проект: «Редактировать» (активен), «Перенести в архив»,
  «Удалить» (`app-destructive`). Архивный проект: «Редактировать»
  (активен), «Восстановить», «Удалить». «Редактировать» —
  первый пункт меню, получает начальный фокус, закрывает меню, вызывает
  selection haptic и ведёт на `/tasks/projects/{id}/edit`. После выбора
  любого действия меню сразу закрывается, отдельного pending в меню нет.

## Мутации

- Архивация/восстановление — `useArchiveProject` / `useUnarchiveProject`
  (`POST /projects/{id}/archive` и `/unarchive`). `onMutate` оптимистично
  меняет `archived_at` в `["projects","overview"]` и сохраняет снимок.
  Успех заменяет проект ответом backend, вызывает success haptic и toast
  «Проект перенесён в архив» / «Проект восстановлен». Не-`404` ошибка
  откатывает кэш, вызывает error haptic и toast «Не удалось перенести
  проект в архив. Попробуйте ещё раз.» / «Не удалось восстановить проект.
  Попробуйте ещё раз.».
- `404` архивации/восстановления считается успехом: кэш не откатывается,
  error haptic/toast не показываются, `["projects"]` инвалидируется
  (проект уже отсутствует).
- Удаление — `useDeleteProject` (`DELETE /projects/{id}`): `onMutate`
  оптимистично убирает проект из обзора. Успех и `404` закрывают модалку,
  вызывают success haptic и toast «Проект удалён». Не-`404` ошибка
  откатывает кэш, вызывает error haptic и оставляет модалку открытой с
  inline-ошибкой «Не удалось удалить проект. Попробуйте ещё раз.»; повтор
  доступен.
- `onSettled` всех трёх мутаций инвалидирует префикс `["projects"]` и
  `["tasks"]` (архивация/удаление скрывают задачи). `["task-series"]` не
  используется. Состояние модалки и выбранный проект ведёт
  `useProjectDeleteFlow`; после закрытия ошибка и цель сбрасываются.
- `DeleteProjectModal` — нижняя шторка на существующем `Modal` с двумя
  панелями: «Вы точно хотите удалить проект **{name}**?», предупреждение
  «Все задачи проекта также будут удалены», «Удалить проект» и отдельная
  «Отмена». Начальный фокус — «Отмена». Шапка `pt-[22px] pb-[16px]`,
  заголовок `16px` с `break-words`, описание `13px`, кнопки `16px`;
  «Удалить проект» — `h-[56px]`, «Отмена» — `h-[50px] rounded-[25px]`.
  Пока идёт удаление, кнопки disabled и `aria-busy`, overlay/Escape не
  закрывают модалку; после закрытия фокус возвращается на триггер.

## Создание проекта `/tasks/projects/new`

- Вход — `CreateProjectFab` на `/tasks/projects` (и в непустом, и в
  пустом списке). FAB построен на общем `FloatingActionButton`
  (`app/components/ui/floating-action-button.tsx`, тот же примитив, что у
  `AddTaskButton`): `50×50`, `rounded-full`, `bg-app-accent text-white`,
  иконка `plus.svg` `24×24`, `aria-label="Создать проект"`, правый край в пределах
  `max-w-md` с `px-4`,
  `bottom: calc(max(30px, var(--app-inset-bottom)) + 80px)`, safe-area
  слева/справа. Нажатие вызывает `haptics.selection()` и ведёт на
  `/tasks/projects/new`.
  Полноширинная кнопка «Создать проект» и подсказка «Разделяйте большие
  планы на маленькие шаги.» удалены; контент списка использует
  `CONTENT_BOTTOM_PADDING_WITH_FAB`, поэтому FAB не перекрывает
  последний блок. Маршрут зарегистрирован в `app/routes.ts` до
  `tasks/:id`, route-модуль — `app/routes/task-project-create.tsx`;
  loader/action нет, данные загружаются React Query после `AuthGate`.
- Экран полноэкранный, не шторка: `<main className="flex flex-1 flex-col">`,
  контент с `px-4` и `paddingBottom: CONTENT_BOTTOM_PADDING`, сверху
  `TaskSegments value="projects"`, снизу `BottomNavigationDock active="tasks"`;
  FAB нет, есть визуально скрытый `h1` «Создание проекта».
  Пока фокус в поле ввода (название/описание), нижняя навигация скрыта:
  `useTextEntryFocus` на контенте + `hidden` у дока, как на главной и
  `/tasks/:id/labels`, поэтому клавиатура не поднимает панель над собой;
  при потере фокуса панель возвращается.
- Нативная `BackButton` Telegram (Bot API 6.1+) показывается через
  `useTelegramBackButton(handleBack)` и скрывается при размонтировании.
  Возврат вызывает selection haptic, затем `navigate(-1)` при
  `shouldGoBack(window.history.state)`, иначе `navigate("/tasks/projects")`.
  В браузере нативная кнопка не показывается, работает история.
- Порядок формы: карточка предпросмотра → сетка цветов → сетка иконок →
  общая ошибка (если есть) → кнопка «Создать». Предпросмотр —
  `ProjectIconBadge size="large"` (`75×75`, глиф `50×50`) с иконкой
  выбранного ключа и фоном `selectedColor.hex`; без доступного цвета —
  `bg-app-track`/`app-text`. Карточка предпросмотра —
  `rounded-[28px] bg-app-card px-[15px] py-3`, gap `15px`. Между
  предпросмотром, цветами и иконками — 23px (root gap 8px +
  `pt-[15px]`). По умолчанию выбрана иконка `book`.
- Поля: `input` «Название» (`placeholder="Название"`,
  `autoComplete="off"`, `maxLength={120}`, `aria-required="true"`) и
  `textarea` «Описание» (`placeholder="Описание"`, `maxLength={5000}`,
  `resize-none`, необязательное); оба — `rounded-[20px] bg-app-track`,
  placeholder — `app-input-hint`; у обоих визуально скрытые `label`
  («Название проекта»/«Описание проекта»), `aria-describedby` и
  `aria-invalid` при ошибке. Название после `trim` — 1…120 символов,
  сообщения «Введите название проекта» и «Название не должно превышать
  120 символов»; описание — до 5000, сообщение «Описание не должно
  превышать 5000 символов». Ошибки полей — `13px`, `app-destructive`,
  `role="alert"`, под полем. Во время pending поля disabled.
- Палитра — существующий `colorsQueryOptions` (`GET /color-palette`, ключ
  `["colors"]`), порядок backend. Состояние — `getColorPickerState` из
  `app/lib/colors/color-picker.ts`: `loading` («Загружаем цвета…»,
  `role="status"`), `error` («Не удалось загрузить цвета» `role="alert"` +
  «Повторить», `refetch`), `empty` («Нет доступных цветов»), `ready`
  (сетка). Фоновый refetch и его ошибка не скрывают закэшированную
  палитру. Эффективный цвет — `pickInitialColorId`: явный выбор
  сохраняется, если он есть в палитре, иначе первый активный цвет; при
  пустой палитре — `null`, «Создать» заблокирована.
- Сетка цветов — карточка `rounded-[28px] bg-app-card p-[15px]`,
  `role="radiogroup"` `aria-label="Цвет проекта"`; адаптивная сетка
  `minmax(38px, 1fr)` с gap `5px` (8 колонок при ширине контента 380px,
  viewport 412px; меньше на узких экранах); ячейка `role="radio"` `40×40`
  с кругом `35×35` цвета
  `color.hex`, `aria-checked`, `aria-label` — название цвета. Выбранная
  ячейка — кольцо `1px app-text`, невыбранная — прозрачная рамка; нажатие
  сразу меняет цвет, обновляет предпросмотр и вызывает selection haptic.
  Во время pending ячейки disabled.
- Сетка иконок — карточка `rounded-[28px] bg-app-card p-[15px]`,
  `role="radiogroup"` `aria-label="Иконка проекта"`; источник —
  `PROJECT_ICON_OPTIONS` (`app/lib/projects/project-icons.ts`), 22 иконки
  в фиксированном порядке: `book`, `briefcase`, `bookmark`, `cake`,
  `calendar`, `campfire`, `cash-banknote`, `credit-card`,
  `device-desktop`, `file`, `file-music`, `flame`, `gift`, `leaf`, `list`,
  `message-circle`, `moon`, `palette`, `pill`, `plane`, `school`, `sun`.
  Адаптивная сетка `minmax(35px, 1fr)` с gap `10px`; высота карточки не
  фиксируется (22 иконки — 3 ряда при ширине контента 380px, viewport
  412px; больше на узких экранах).
  Ячейка `role="radio"` `35×35` с глифом `24×24` `app-text` на
  `app-track`, `aria-label` — русское название; выбранная — рамка `1px
  app-accent`. Нажатие сразу меняет иконку предпросмотра и вызывает
  selection haptic; во время pending ячейки disabled.
- CTA «Создать/Сохранить» рендерится локально: `h-[50px] w-full
  rounded-[28px]`, `16px` SemiBold; общий `BottomSheetPrimaryAction`
  (radius 25px) не меняется.
- `POST /projects` через `createProject`/`apiRequest`; тело
  `{ name, description, color_id, icon }`: `name` обрезан, пустое
  описание после `trim` отправляется как `null`, иначе без изменения,
  `color_id` — эффективный цвет, `icon` — выбранный ключ. Кнопка
  «Создать» активна только при непустом названии после `trim`, палитре в
  `ready` с выбранным цветом и отсутствии pending. Во время pending
  кнопка показывает «Создаём…», получает `aria-busy`, поля и обе сетки
  disabled, повторное нажатие не отправляет второй запрос; уход с экрана
  запрос не отменяет.
- Успех: при наличии кэша созданный проект вставляется в `["projects"]`
  и `["projects","overview"]` через `insertProjectSorted` (сначала
  активные, затем архивные; внутри — `lower(name)`, затем `id`), затем
  инвалидируется `["projects"]`; вызываются success haptic и toast
  «Проект создан», выполняется `navigate("/tasks/projects", { replace:
  true })`. `["tasks"]` и детали задач не трогаются.
  Если экран размонтирован до ответа, кэш и toast обновляются, но
  принудительного перехода нет (mounted guard).
- Ошибки: error haptic; `409` — под полем названия «Проект с таким
  названием уже есть» без общей ошибки, очищается при изменении названия;
  `400/422` — «Проверьте название, описание и цвет проекта и попробуйте
  ещё раз.»; `429` — «Слишком много запросов. Попробуйте позже.»; `5xx` —
  «Сервис временно недоступен. Попробуйте ещё раз.»; сеть — «Не удалось
  подключиться. Проверьте сеть и попробуйте ещё раз.»; прочее — «Не
  удалось создать проект. Попробуйте ещё раз.». Общая ошибка показывается
  над кнопкой и очищается при изменении названия или описания; введённые
  значения не сбрасываются.
- `RouteSkeleton` имеет точную ветку `/tasks/projects/new` (и вариант с
  завершающим `/`) и рендерит `ProjectCreateSkeleton`
  (`aria-label="Загружаем создание проекта"`, `role="status"`,
  `aria-busy="true"`). SSR отдаёт только скелетон и публичный `meta`; формы,
  полей и палитры в SSR-разметке нет.

## Редактирование проекта `/tasks/projects/:id/edit`

- Вход — пункт «Редактировать» в меню карточки активного или архивного
  проекта: selection haptic, меню закрывается, переход на
  `/tasks/projects/{id}/edit`. Прямой заход по URL поддерживается.
  Маршрут зарегистрирован в `app/routes.ts` после `new`/`archive` и до
  `tasks/:id`; route-модуль — `app/routes/task-project-edit.tsx`;
  loader/action нет, данные загружаются React Query после `AuthGate`.
- Данные — `projectDetailQueryOptions` из `app/lib/projects/projects-query.ts`:
  ключ `["projects","detail",projectId]` (под префиксом `["projects"]`),
  `fetchProject` — `GET /projects/{projectId}`. `initialData` берётся из
  закэшированных `["projects","overview"]`/`["projects"]`; при прямом
  заходе выполняется запрос. Невалидный `id` и `404` показывают
  `ProjectEditError kind="not-found"` («Проект не найден», «Назад»);
  прочие ошибки — `kind="load-error"` («Не удалось загрузить проект»,
  «Повторить»); загрузка — `ProjectCreateSkeleton mode="edit"`
  (`aria-label="Загружаем проект"`). Фоновый refetch не скрывает данные.
- Экран полноэкранный, как создание:
  `<main className="flex flex-1 flex-col">`, контент `px-4` с
  `paddingBottom: CONTENT_BOTTOM_PADDING`, `TaskSegments value="projects"`,
  `BottomNavigationDock active="tasks"`, нативная `BackButton`; FAB нет.
  Визуально скрытый `h1` и `aria-label` формы — «Редактирование
  проекта». Нижняя навигация скрывается при фокусе в поле ввода так же,
  как на создании: `useTextEntryFocus` + `hidden` у дока.
- Форма переиспользует `ProjectCreateView`/`ProjectCreateForm` с
  `mode="edit"`, `projectCreateSchema`/`projectCreateResolver`,
  `ProjectColorGrid`, `ProjectIconGrid` и
  `ProjectIconBadge size="large"`. Предзаполнение: `name` —
  `project.name`, `description` — `project.description ?? ""`, цвет —
  `project.color.id` (если цвета нет в палитре, `pickInitialColorId`
  выбирает первый активный), иконка —
  `project.icon ?? DEFAULT_PROJECT_ICON_KEY` (`book`).
- Валидация как у создания: название после `trim` — 1…120, описание —
  до 5000; ошибки полей «Введите название проекта», «Название не должно
  превышать 120 символов», «Описание не должно превышать 5000
  символов». Палитра — `colorsQueryOptions` (`["colors"]`) с состояниями
  `loading/error/empty/ready`; при пустой палитре «Сохранить»
  заблокирована. Кнопка «Сохранить» активна при непустом названии,
  палитре в `ready` с выбранным цветом и отсутствии pending; во время
  отправки поля и сетки disabled, текст «Сохраняем…», `aria-busy`,
  повторная отправка не уходит.
- Отправка — `PATCH /projects/{projectId}` через `updateProject` с
  `ProjectUpdateInput = Partial<ProjectCreateInput>`; тело
  `buildProjectUpdateInput` содержит все четыре поля:
  `{ name: trim(), description: null при пустом после trim, color_id, icon }`.
  Оптимистичного обновления нет: экран ждёт ответ.
- `useUpdateProject` при успехе обновляет `["projects","detail",id]`
  ответом, вставляет/заменяет проект в закэшированных `["projects"]` и
  `["projects","overview"]` (если кэш есть) через `insertProjectSorted`
  (сначала активные, затем архивные; внутри — `lower(name)`, затем `id`),
  инвалидирует `["projects"]`, вызывает success haptic и toast «Проект
  изменён». Затем — `navigate(-1)` при наличии истории, иначе
  `/tasks/projects` (replace); из архива обычный возврат идёт по истории
  на архив. `["tasks"]` не инвалидируется. Если
  экран размонтирован до ответа, кэш и toast обновляются, но
  принудительного перехода нет.
- Ошибки: error haptic, экран остаётся открытым, значения не
  сбрасываются. `409` — под полем названия «Проект с таким названием уже
  есть» без общей ошибки, очищается при изменении названия; `400/422` —
  «Проверьте название, описание и цвет проекта и попробуйте ещё раз.»;
  `429` — «Слишком много запросов. Попробуйте позже.»; `5xx` — «Сервис
  временно недоступен. Попробуйте ещё раз.»; сеть — «Не удалось
  подключиться. Проверьте сеть и попробуйте ещё раз.»; `404` — «Проект
  не найден», дополнительно инвалидируются детальный ключ и
  `["projects"]`; прочее — «Не удалось изменить проект. Попробуйте ещё
  раз.». Общая ошибка показывается над «Сохранить» и очищается при
  изменении названия или описания.
- `RouteSkeleton` имеет точную ветку `/tasks/projects/:id/edit` (и
  вариант с завершающим `/`) и рендерит
  `ProjectCreateSkeleton mode="edit"`. SSR отдаёт только скелетон и
  публичный `meta`; значений проекта, полей, палитры и иконок в разметке
  нет.

## Загрузка, ошибки и архив

- Начальная загрузка — `ProjectsPageSkeleton` (`aria-label="Загружаем
  проекты"`) и `ArchiveProjectsSkeleton` (`aria-label="Загружаем архив
  проектов"`), оба `role="status"`, `aria-busy="true"`; они же
  используются в `RouteSkeleton` для точных путей `/tasks/projects` и
  `/tasks/projects/archive`. Скелетоны повторяют геометрию: сегменты
  `h-[50px] rounded-[28px]`, статистика `h-[81px] rounded-[28px]`,
  строка архива `h-[50px] rounded-[25px]`, карточки
  `h-[165px] rounded-[28px]`, сетка `gap-x-[10px] gap-y-2`; у архива
  секция `pt-[15px]`. Фоновый refetch не скрывает загруженные данные.
- Ошибка без кэша — `ProjectsErrorView` (`variant="list" | "archive"`) с
  сегментами, заголовком, подписью и `role="alert"` «Не удалось загрузить
  проекты» + «Повторить» (`query.refetch()`).
- Ошибка при наличии кэша — экран остаётся, под заголовком показывается
  `ProjectsInlineError` (`role="alert"`) «Не удалось обновить проекты» +
  «Повторить».
- Архив: заголовок «Архив проектов», подпись «Тут хранятся архивы ваших
  проектов, при необходимости вы можете их восстановить.», статистика
  только при `archived.length > 0` (`activeCount` + «выполненных задач»),
  секция «Проекты» с верхним отступом `15px`. Пустой архив показывает
  карточку «Архив проектов пуст»
  без статистики; после удаления последнего архивного проекта экран сразу
  переходит в пустое состояние. Кнопки создания и строки архива на архиве
  нет.

## SSR и проверки

- SSR отдаёт только скелетон (`AuthGate` в состоянии `booting`): в `<body>`
  нет названий, прогресса и статистики проектов, а на
  `/tasks/projects/new` и `/tasks/projects/:id/edit` — формы, полей,
  значений проекта, палитры и иконок; публичные `meta` всех маршрутов в
  `<head>` допускаются.
- Тесты — Vitest в среде `node`, `*.test.ts` рядом с модулем; компоненты
  рендерятся через `renderToStaticMarkup`, мутации проверяются фабриками
  опций с реальным `QueryClient`, без jsdom и Testing Library. Ручные
  проверки в Telegram обязательны.
- Проверки — в `docs/agents/qa.md` (разделы «`/tasks/projects`»,
  «`/tasks/projects/new`», «`/tasks/projects/:id/edit`» и
  «`/tasks/projects/archive`»).

## Связанные общие правила

- Сегменты и нижняя навигация — `docs/agents/features/today-tasks.md` и
  `docs/agents/features/search.md`.
- Краткий роутер по редактированию проекта — `docs/agents/features/project-edit.md`.
- Токены, карточки и меню — `docs/agents/ui.md`.
- Кэш, мутации и инвалидации — `docs/agents/data-and-state.md`.
- API проектов — `docs/api.md` §7 (не менять в этой итерации).
