# UI и стили

- Только Tailwind CSS 4 через `@tailwindcss/vite`; без CSS-модулей и styled-components.
- Семантические токены: `tg-bg`, `tg-secondary-bg`, `tg-text`, `tg-hint`, `tg-link`, `tg-button`, `tg-button-text`, `tg-accent`, `tg-section-bg`, `tg-destructive`, `tg-separator`, `tg-bottom-bar`.
- Палитра `app-*` — основа UI главного экрана (`docs/specs/2026-11-02-home-dashboard/spec.md`), быстрого создания задачи (форма, шаги, общие шторки и примитивы), деталей, поиска и экранов проектов, light/dark через `data-app-theme`. `tg-*` остаются для Telegram chrome и будущих Telegram-native поверхностей; не переводить главный экран и шторки быстрого создания обратно на `tg-*` без пересмотра спек.
- Переиспользуемые примитивы — в `app/components/ui/`; композицию классов делать через `cn()`.
- `ProjectIconBadge` — единственное место круглого бейджа проекта (шторка
  «Проект», чип под инпутом, `/tasks/:id/project` и предпросмотр
  `/tasks/projects/new`); фон — `project.color.hex` из backend, иконка
  белая; `NO_PROJECT_ICON` (`no-project.svg`) используется только для
  «Без проекта» на `bg-app-track` с `app-text`, неизвестная иконка
  реального проекта остаётся `file.svg`. Вариант `size="large"` —
  `75×75` с глифом `50×50` (предпросмотр создания и редактирования
  проекта). Чип меток
  остаётся на `tag.svg`/`tag-plus.svg`; списки меток и проектов идут без
  зазоров между строками, строки `50px`, разделитель — под каждой строкой,
  кроме последней, и отступ `mt-[15px]` от поиска; список меток имеет
  `px-[15px]`, список проектов — полную ширину от поиска. Исключение —
  `/tasks/:id/project`: бейдж тот же, но строки `47px`.
- `/tasks/:id/labels`: строки меток — `tag-raw.svg` `18×18` цвета
  `label.color.hex` из backend; кнопка «Создать метку» — `tag-plus.svg`
  `18×18`, фон `app-card`, радиус `25px`, высота `50px`, текст
  `app-accent`, открывает `CreateLabelSheet`.
- Шторка создания метки: шаг формы — поле «Название метки» высотой
  `52px` и радиусом `25px` (фон `app-card`, граница `app-stroke`),
  строка «Цвет» высотой `52px` с кружком `18×18` цвета `color.hex`,
  названием цвета и `chevron-right.svg` `24×24` в состоянии `ready`;
  шаг цвета — expanded-шторка со списком `radiogroup` (`role="radio"`,
  `aria-checked`): строки `52px`, `check.svg` `24×24` `app-accent`,
  кружок `18×18`, разделители `app-stroke`; кнопки шагов —
  `BottomSheetPrimaryAction`.
- `/tasks/projects` и `/tasks/projects/archive`: сетка карточек в две
  колонки, `gap-x-[10px] gap-y-2`; карточка `min-h-[165px]`,
  `rounded-[25px] bg-app-card p-[15px]`. Иконка проекта `26×26` в inline
  `project.color.hex`, кнопка «⋯» `18×18` с областью нажатия не меньше
  `36×36`. Название `15px` SemiBold/`18px`, подпись `12px`, прогресс —
  трек `h-1 bg-app-track` и заполнение цвета проекта (при `total === 0` —
  `4px`), подпись `10px`. Секция карточек непустого списка — `pt-4`,
  заголовок `15px` SemiBold `app-text-secondary`, «Посмотреть все (N)»
  `13px` `app-accent`.
- Карточка статистики проектов: `rounded-[25px] bg-app-card p-[15px]`,
  контент `min-h-[51px]` (высота блока `81px`), разделитель
  `1px bg-app-stroke`; числа `24px` Bold/`29px` tracking `-0.8px`
  (`app-text` и `app-accent`), подписи `12px` `app-text-secondary`.
- Заголовок экрана проектов — `24px` Bold/`29px` tracking `-0.8px`,
  подпись `13px`; блок заголовка `px-[15px]` с gap `5px`; сегменты
  `py-[15px]`. Строка «Архив проектов» — `50px`, `px-4`, радиус `25px`,
  иконка `21×21`, текст `14px`, счётчик `13px`. Создание проекта —
  общий `FloatingActionButton` (`CreateProjectFab`): кнопка `50×50`,
  `rounded-full`,
  `border border-app-fab-stroke bg-app-card text-app-accent`, иконка
  `edit.svg`, `shadow-[0_0_20px_rgba(0,0,0,0.25)]`,
  `active:opacity-70`; правый край в пределах `max-w-md` с `px-4`,
  `bottom: calc(max(30px, var(--app-inset-bottom)) + 80px)`, safe-area
  слева/справа; контент списка — `CONTENT_BOTTOM_PADDING_WITH_FAB`.
  Полноширинной кнопки «Создать проект» и подсказки больше нет; на
  архиве FAB не показывается.
- `/tasks/projects/new`: карточка предпросмотра `rounded-[25px]
  bg-app-card` высотой `279px` без сообщений об ошибках, padding `15px` по
  горизонтали и `12px` по вертикали, gap `15px`; бейдж —
  `ProjectIconBadge size="large"` (`75×75`, глиф `50×50`). Поле названия
  `50px` с горизонтальным padding `15px` (вертикальное центрирование из
  высоты), описание `100px` с padding `15px` по горизонтали и вертикали;
  оба — радиус `25px`, фон `app-track`, текст и placeholder `15px`
  (`app-text`/`app-text-secondary`).
  Карточки цветов и иконок — `rounded-[25px] bg-app-card p-[10px]`,
  gap `5px`; ячейка цвета `40×40`
  с кругом `35×35`, кольцо выбранного цвета `1px app-stroke`; ячейка
  иконки `35×35` с глифом `24×24` `app-text` на `app-track`, рамка
  выбранной — `1px app-accent`; невыбранные — прозрачная рамка. Кнопка
  «Создать» — `50px`, радиус `25px`; ошибки — `13px` `app-destructive`,
  статусы палитры — `15px` `app-text-secondary`, «Повторить» — `13px`
  SemiBold `app-accent`.
- Меню проекта: поповер `177×114` (`w-[177px]`), `p-[15px]`, gap `12px`,
  радиус `25px`, `border border-app-stroke`, `bg-app-card`; пункты `h-5`,
  `13px`, иконки `20×20`, destructive — `app-destructive`.
- Модалка удаления проекта: две панели `rounded-[25px] bg-app-card`,
  заголовок и предупреждение `13px`, кнопка удаления `48px`
  `app-destructive`, «Отмена» `50px` `app-accent`, нижний safe-area.
- Только токены `app-*`; исключение — inline `project.color.hex` для иконки
  и заполнения прогресса карточки. `dark:` не использовать.
- Каркас мобильный: контент ограничен `max-w-md`, отступы безопасных зон уже учтены в `AppShell`.
- Внешний вид главного экрана зафиксирован в `docs/specs/2026-11-02-home-dashboard/spec.md`; остальные экраны и продуктовые тексты — нет. Не выдумывать продуктовые сценарии.

## Связанные общие правила

- Шапка шторки и поведение detail-шторок быстрого создания — в `docs/agents/features/quick-add.md`.
- UI экрана поиска и шторок фильтров — в `docs/agents/features/search.md`.
- UI деталей задачи — в `docs/agents/features/task-detail.md`.
- Карточки, меню и пустые состояния проектов — в `docs/agents/features/projects.md`.
