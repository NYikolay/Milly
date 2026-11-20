# UI и стили

- Только Tailwind CSS 4 через `@tailwindcss/vite`; без CSS-модулей и styled-components.
- Глобальный сброс iOS tap highlight: `-webkit-tap-highlight-color: transparent`; pressed-состояния задаются через `active:*`.
- Семантические токены: `tg-bg`, `tg-secondary-bg`, `tg-text`, `tg-hint`, `tg-link`, `tg-button`, `tg-button-text`, `tg-accent`, `tg-section-bg`, `tg-destructive`, `tg-separator`, `tg-bottom-bar`.
- `app-text-secondary` — light `#7A7D83`, dark `#848487`; `app-hint` —
  light `#8A9499`, dark `#A2ACB0`; `app-input-hint` — `#707579` в обеих темах
  и используется только для placeholder/hint внутри инпутов.
- Радиусы: карточки и строки-карточки — `20px`; карточка деталей и
  проект — `28px`, приоритет/метки и мастер напоминаний — `25px`,
  карточки правил — `28px`; модалки/шиты/поповеры (кроме меню повтора —
  `28px`) и кнопки действия высотой `50px` — `25px`; поиск, инпуты и
  плашки ввода времени — `15px`, кроме `SearchField` с
  `variant="stroke"` на `/tasks/search`, `/tasks/:id/project` и
  `/tasks/:id/labels` — `28px`. Ячейки календаря — `25px`; чипы быстрого
  создания на главной — `30px`, `radius 25px`.
- `OptionChip` (`app/components/ui/option-chip.tsx`) — высота `45px`:
  текстовый чип — радиус `28px`, padding `10px`, текст `13px`, gap `5px`,
  chevron `16px`; иконочный — круг `45×45` (`rounded-[50px]`), иконка
  `18px` (на `/tasks/search` у «Все фильтры» — `24px`). Используется
  в панели фильтров `/tasks/search`.
- `SearchField` — `variant="track"` (радиус `15px`, `bg-app-track`) для
  поиска проектов/меток в шторках фильтров и шагах быстрого создания;
  `variant="stroke"` (`/tasks/search`, `/tasks/:id/project`,
  `/tasks/:id/labels`) — `bg-app-card`, border `1px app-stroke`, радиус
  `28px`, высота `45px`, padding `15px`, gap `10px`, иконка `20px`,
  текст и placeholder `16px`.
- Горизонтальные ленты (панель фильтров и быстрый календарь
  `/tasks/search`) — `overflow-x-auto`, `touch-pan-x`, скрытый
  scrollbar. У правого края ленты быстрого календаря — градиент `40px`
  от `app-card` к прозрачному (`pointer-events-none`, `aria-hidden`);
  он виден только при наличии контента справа и исчезает в конце
  (`opacity`, `200ms`, без анимации при `prefers-reduced-motion`).
- Нижняя навигация (`BottomNavigation`) — плавающая капсула высотой
  `65px` (`rounded-[28px]`, `px-6`, `py-1`; с учётом `px-4` дока — 40px
  от края экрана, на ширине `<360px` — `px-4`): полупрозрачный фон
  (`--app-nav-bg`: light `rgba(255, 255, 255, 0.72)`, dark
  `rgba(46, 46, 48, 0.6)`), background blur `28px` и тень
  (`--app-nav-shadow`: light `0 10px 30px rgba(15, 23, 42, 0.08)`,
  dark `0 6px 18.9px rgba(0, 0, 0, 0.1)`); без glass-эффекта —
  без блика, светлой кромки и `saturate`.
  Вкладки распределены `justify-between`, у всех одинаковая ширина
  `54px` — центры иконок стоят на равном шаге; подписи
  `whitespace-nowrap` не обрезаются и при необходимости выходят в зазор
  между пунктами. Иконка `24×24` (`22×22` у «Задач»),
  подпись `12px` regular с `line-height: 140%`; активная вкладка
  выделяется только цветом `app-tab-accent` (light `#007AFF`, dark
  `#387AFF`), без фоновой заливки, неактивные — `app-tab-inactive`
  (light `rgba(60, 60, 67, 0.6)`, dark `rgba(255, 255, 255, 0.6)`). «Воркспейсы»
  используют `laptop.svg`. Высота `65px`, 4 вкладки.
- Кольцо фокуса текстовых инпутов (поиск, название/описание задачи и
  проекта, название метки, поля времени) — `outline-2`, `-outline-offset-2`,
  `outline-app-accent/45`. Карточка быстрого создания на главной вместо
  кольца получает бордер `app-stroke-active` (light `#C7C7CC`, dark
  `#31373F`). У кнопок и
  остальных интерактивных элементов остаётся полный `outline-app-accent`.
- Текст в текстовых инпутах — `16px`: при меньшем размере iOS/WKWebView
  (Telegram) автоматически зумит страницу при фокусе и не возвращает
  масштаб после потери фокуса. Не уменьшать ниже `16px`.
- Числовые поля «Интервал» и «Количество повторов» — интервал `114×49`
  (`h-[49px] w-[114px]`, semibold `app-accent`) и количество `65×51`
  (`h-[51px] w-[65px]`, regular `app-text`); фон `app-track`, радиус
  `15px`, текст по центру `16px`, `inputMode="numeric"`; подпись
  «повторов» — `16px` `app-text`; кольцо фокуса — как у текстовых полей
  (`outline-2`, `-outline-offset-2`, `outline-app-accent/45`).
- Палитра `app-*` — основа UI главного экрана (`docs/specs/2026-11-17-home-dashboard-refresh/spec.md`), быстрого создания задачи (форма, шаги, общие шторки и примитивы), деталей, поиска и экранов проектов. Тема следует `Telegram.WebApp.colorScheme`; вне Telegram — `prefers-color-scheme`; light-значения в `:root`, dark — в `:root[data-app-theme="dark"]`. Тени календаря, поповеров и тостов — парные токены `app-calendar-*`, `app-popover-shadow`, `app-toast-shadow`. `tg-*` остаются для Telegram chrome и будущих Telegram-native поверхностей; не переводить главный экран и шторки быстрого создания обратно на `tg-*` без пересмотра спек.
- Переиспользуемые примитивы — в `app/components/ui/`; композицию классов делать через `cn()`.
- Кнопки подтверждения внутри `BottomSheet` (шаги, формы, фильтры)
  рендерятся через `BottomSheetFooter`: `sticky`-слой у нижнего края тела,
  `mt-auto`, фон `bg-app-card`; тела шторок задают
  `px-[15px] pt-[15px]`, а нижний отступ `15px` даёт футер. Контент
  прокручивается под кнопкой. В expanded-шторках футер поднимается
  над клавиатурой через `--sheet-footer-offset`; спейсер и смещение
  футера анимируются от одного `MotionValue`, а старт движения привязан
  к `focus`/`blur` текстового поля, поэтому кнопка движется синхронно
  с клавиатурой; поздние частичные измерения не дают кнопке кратко
  провалиться вниз — они игнорируются до конца окна перехода, а
  нулевая высота подтверждается.
- `ProjectIconBadge` — единственное место круглого бейджа проекта (шторка
  «Проект», чип под инпутом, `/tasks/:id/project` и предпросмотр
  `/tasks/projects/new`); фон — `project.color.hex` из backend, иконка
  белая; `NO_PROJECT_ICON` (`no-project.svg`) используется только для
  «Без проекта» на `bg-app-track` с `app-text`, неизвестная иконка
  реального проекта остаётся `file.svg`. Вариант `size="large"` —
  `75×75` с глифом `50×50` (предпросмотр создания и редактирования
  проекта). Чип меток
  остаётся на `tag.svg`/`tag-plus.svg`; списки меток и проектов идут без
  зазоров между строками и с отступом `mt-[15px]` от поиска. В шагах
  быстрого создания строки проекта — `59px` (`58px` последняя), строки
  меток — `52px` с разделителем под каждой, строки приоритета — `52px`
  (`51px` последняя), текст строк `16px`, зазор иконка/текст `10px`; в
  остальных шторках строки `50px`, разделитель — под каждой строкой, кроме
  последней, а список меток имеет `px-[15px]`. Исключения — шторки
  фильтров `/tasks/search` (строки `51–59px`, см.
  `docs/agents/features/search.md`); на `/tasks/:id/project` строки
  `59px` (`58px` последняя), на `/tasks/:id/labels` — `52px` (`51px`
  последняя), бейдж проекта тот же.
- `TaskDetailCard` — `rounded-[28px] bg-app-card px-[15px] py-[15px]`;
  строки `51px` без промежутков, подпись `16px/1.3`, иконки `20×20`
  (приоритет — `18×18`), зазор внутри ведущей группы — `10px`,
  между ведущей группой и значением — `10px` (у «Метки»/«Проект» —
  `11px`), значение `13px/1.4`, шеврон `18×18`.
  Строка «Изменить название и описание задачи» — `51px`, `edit.svg`
  `20×20`, gap `5px`, текст `16px/1.3` `app-accent`, без шеврона.
  Кнопки действий — `h-[50px] rounded-[28px] text-[16px] font-normal`,
  блок с `pt-[15px]` и gap `8px`.
- `/tasks/:id/priority`: карточка
  `rounded-[25px] bg-app-card px-[15px] py-[15px]`, строки `52px` (`51px`
  последняя), gap `15px`, текст `16px`, галочка `24×24` `app-accent`.
- `/tasks/:id/project`: порядок — заголовок, подпись, поиск
  `SearchField variant="stroke"` в обёртке `py-[15px]`, подсказка,
  карточка `rounded-[28px] bg-app-card p-[15px]`, подпись серии;
  строки `59px` (`58px` последняя), gap `15px`, текст `16px`, бейдж
  `28×28`; внутренний контент — `py-[15px]`, gap `10px`.
- `/tasks/:id/reminders`: мастер-карточка
  `h-[58px] rounded-[25px] bg-app-card px-[15px]`, подпись `16px`;
  карточки правил `rounded-[28px] bg-app-card p-[15px]` с внутренним
  gap `10px`; поле количества `114×49`, `SelectField size="large"`
  `51px`, `TimeInput size="compact"` `49px`.
- `SeriesScopeSelector` — плашка
  `h-[50px] rounded-[28px] bg-app-card p-[5px]` с gap `0`; сегменты
  `rounded-[25px]`, текст `13px/1.4`; подсказка `13px/1.4` с
  `hintClassName` (по умолчанию `px-[15px]`, в шторке срока — `px-0`).
- `/tasks/:id/labels`: перед кнопкой создания —
  `SearchField variant="stroke"` в обёртке `py-[15px]` (при наличии
  меток); строки меток `52px` (`51px` последняя), `tag-raw.svg` `18×18`
  цвета `label.color.hex` из backend, текст `16px`, зазор `10px`,
  карточка `rounded-[25px] bg-app-card px-[15px] py-[15px]`; кнопка
  «Создать метку» — `tag-plus.svg` `20×20`, фон `app-card`, радиус
  `25px`, высота `50px`, текст `16px` SemiBold `app-accent`, открывает
  `CreateLabelSheet`.
- Шторка создания метки: форма с `pt-[15px]`; подписи «Название *» и
  «Цвет» — `16px`, справа счётчик `{name.length}/60` `13px`
  `app-input-hint`; поле «Название метки» высотой `50px` и радиусом
  `28px` (фон и граница `app-stroke`); строка «Цвет» высотой `52px`
  с кружком `18×18` цвета `color.hex`, названием цвета `16px` и
  `chevron-right.svg` `18×18` в состоянии `ready`; оба шага
  открываются в expanded-шторке на всю высоту; шаг цвета — список
  `radiogroup` (`role="radio"`, `aria-checked`): строки `52px`,
  `check.svg` `24×24` `app-accent`, кружок `18×18`, название цвета
  `16px`, разделители `app-stroke`; кнопки шагов —
  `BottomSheetPrimaryAction`.
- `/tasks/projects` и `/tasks/projects/archive`: сетка карточек в две
  колонки, `gap-x-[10px] gap-y-2`; карточка `h-[165px]`,
  `rounded-[28px] bg-app-card p-[15px]`. Иконка проекта `25×25` в inline
  `project.color.hex`, кнопка «⋯» `18×18` с областью нажатия не меньше
  `36×36`. Название `16px` SemiBold/`19px`, подпись `13px`, прогресс —
  трек `h-[5px] bg-app-track` и заполнение цвета проекта (при `total === 0` —
  `4px`), подпись `12px`. Секция карточек непустого списка — `pt-4`
  (в архиве `pt-[15px]`), заголовок `16px` SemiBold/`19px`
  `app-text-secondary`, «Посмотреть все (N)» `13px` `app-accent`.
- Карточка статистики проектов: `rounded-[28px] bg-app-card p-[15px]`,
  контент `min-h-[51px]` (высота блока `81px`), разделитель
  `1px bg-app-stroke`; числа `24px` Bold/`29px` tracking `-0.8px`
  (`app-text` и `app-accent`), подписи `13px` `app-text-secondary`.
- Заголовок экрана проектов — `24px` Bold/`29px` tracking `-0.8px`,
  подпись `13px`; блок заголовка `px-[15px]` с gap `5px`; сегменты
  `py-[15px]`. Строка «Архив проектов» — `50px`, `px-4`, радиус `25px`,
  иконка `21×21`, текст `16px`/`21px`, счётчик `13px`, шеврон `18×18`,
  press `active:opacity-70`. Создание проекта —
  общий `FloatingActionButton` (`CreateProjectFab`): кнопка `50×50`,
  `rounded-full`, `bg-app-accent text-white`, иконка `plus.svg` `24×24`,
  `shadow-[0_0_20px_rgba(0,0,0,0.25)]`,
  `active:opacity-70`; правый край в пределах `max-w-md` с `px-4`,
  `bottom: calc(max(30px, var(--app-inset-bottom)) + 80px)`, safe-area
  слева/справа; контент списка — `CONTENT_BOTTOM_PADDING_WITH_FAB`.
  Полноширинной кнопки «Создать проект» и подсказки больше нет; на
  архиве FAB не показывается.
- `/tasks/projects/new`: карточка предпросмотра
  `rounded-[28px] bg-app-card` высотой `279px` без сообщений об ошибках,
  padding `15px` по
  горизонтали и `12px` по вертикали, gap `15px`; бейдж —
  `ProjectIconBadge size="large"` (`75×75`, глиф `50×50`). Поле названия
  `50px` с горизонтальным padding `15px` (вертикальное центрирование из
  высоты), описание `100px` с padding `15px` по горизонтали и вертикали;
  оба — радиус `20px`, фон `app-track`, текст и placeholder `16px`
  (`app-text`/`app-input-hint`).
  Карточки цветов и иконок — `rounded-[28px] bg-app-card p-[15px]`,
  сетка цветов `minmax(38px, 1fr)` gap `5px`, иконок
  `minmax(35px, 1fr)` gap `10px`; ячейка цвета `40×40` с кругом `35×35`,
  кольцо выбранного цвета `1px app-text`; ячейка иконки `35×35` с глифом
  `24×24` `app-text` на `app-track`, рамка выбранной — `1px app-accent`;
  невыбранные — прозрачная рамка. Кнопка «Создать» — `50px`, радиус
  `28px`; ошибки — `13px` `app-destructive`, статусы палитры — `15px`
  `app-text-secondary`, «Повторить» — `13px` SemiBold `app-accent`.
- Меню проекта: поповер `177×114` (`w-[177px]`), `p-[15px]`, gap `12px`,
  радиус `25px`, `border border-app-stroke/50`, `bg-app-card/60`,
  `backdrop-blur-[48px]`; появление `opacity`/`y` 150ms ease-out, при
  `prefers-reduced-motion` без анимации. Пункты `h-5`, `13px`, иконки
  `20×20`, destructive — `app-destructive`.
- Меню повтора — якорный поповер через портал в `document.body`
  (`position: fixed`, `z-[60]`): ширина равна строке-якорю, левый край
  не ближе `15px` к краю вьюпорта, зазор `8px`, радиус `28px`,
  `bg-app-card`, `border border-app-stroke`, padding `15px`, тень
  `--app-popover-shadow` (light `0 12px 40px rgba(15, 23, 42, 0.16)`,
  dark `0 12px 40px rgba(0, 0, 0, 0.25)`). При нехватке места снизу меню
  открывается вверх (`flip`), `maxHeight` ограничивает высоту, при
  переполнении — скролл (`overflow-y-auto`, `overscroll-contain`).
  Пункты — не меньше `53px`, текст `16px`; «Настроить...» `app-accent`,
  разделитель под каждым пресетом, под «Настроить...» его нет. Шеврон
  строки-якоря — `chevron-up-down.svg` `24×24` `app-text`.
- Анимации меню, смены месяца и раскрытия секций — только
  `motion/react`: меню повтора — `opacity`/`scale`/`y`, `160ms`,
  `easeOut`; смена месяца календаря — `AnimatePresence mode="wait"` с
  ключом `year-month`, `180ms`, сдвиг `24px` по направлению навигации;
  раскрытие секций и календарей — `Collapsible`, `220ms`, `easeOut`.
  При `prefers-reduced-motion` (`useReducedMotion`) масштаб и сдвиг
  меню/календаря отключаются, высота `Collapsible` меняется без
  анимации. Короткие микропереходы (нажатие, поворот шевронов, цвета)
  остаются на Tailwind-классах `transition-opacity`,
  `transition-transform`, `transition-colors`.
- Индикатор свайпа назад — fixed-слой `z-30` (`pointer-events-none`,
  `aria-hidden`), слева по центру с `--app-inset-left`; плашка `44×44`,
  `rounded-full bg-app-icon-button text-app-icon`, иконка
  `chevron-left.svg` `24×24` через `AssetIcon`. Появление — `opacity`,
  `scale` 0.8→1 и `x` −16px→0 от прогресса жеста, исчезновение —
  `~160ms` `easeOut`; при `prefers-reduced-motion` — только `opacity`.
- Новые модалки, шторки и поповеры обязаны иметь
  `role="dialog" aria-modal="true"`, `role="listbox"` или `role="menu"`,
  иначе свайп от левого края не увидит открытый оверлей.
- Модалка удаления проекта: две панели `rounded-[25px] bg-app-card`,
  заголовок и предупреждение `13px`, кнопка удаления `48px`
  `app-destructive`, «Отмена» `50px` `app-accent`, нижний safe-area.
- Только токены `app-*`; исключения — inline `project.color.hex` для
  иконки и заполнения прогресса карточки. Тень поповеров меню повтора и
  `SelectField` — токен `--app-popover-shadow`. `dark:` не использовать.
- Каркас мобильный: контент ограничен `max-w-md`, отступы безопасных зон уже учтены в `AppShell`.
- Всплывающие уведомления (`AppToaster`) — снизу по центру, карточка
  `min-h-[62px] rounded-[28px] bg-app-card px-4 py-3`, gap между иконкой и
  текстом `16px`; заголовок `15px` regular, описание `13px`
  `app-text-secondary`; иконка — бейдж `32×32` `bg-app-accent-soft` с
  глифом `20×20` (`app-success` / `app-warning` / `app-destructive`);
  поверх содержимого — радиальное свечение цвета типа
  (`--app-toast-*-glow`) слоем `::after`, тень — три слоя из Figma. По
  бокам — `15px`; снизу — на `14px` выше нижней навигации:
  `calc(max(30px, var(--app-inset-bottom)) + 79px)` (65px навбар + 14px
  зазор). При сжатии layout viewport (клавиатура в Telegram iOS) `bottom`
  уменьшается на `layoutInset` через CSS-переменную
  `--app-toast-layout-inset`: `useToastLayoutInset` пишет её синхронно в
  обработчике resize, без React-рендера, поэтому тост сохраняет экранную
  позицию и не дёргается во время анимации клавиатуры (может уйти под
  клавиатуру). Конфигурация — `APP_TOASTER_PROPS`; иконки показываются у
  success, error и warning.
- Внешний вид главного экрана зафиксирован в `docs/specs/2026-11-17-home-dashboard-refresh/spec.md`; остальные экраны и продуктовые тексты — нет. Не выдумывать продуктовые сценарии.
- Главная: шапка `75px` с аватаром `45px` и кнопкой настроек `45px`; карточка прогресса `radius 28px` с кольцом `40px` (`DailyProgressRing`, дуга против часовой от 12 часов, accent-точка при `total === 0`); композер и FAQ — `radius 28px`; заголовки секций — `16px/600`. Контент — `px-4` (16px).

## Связанные общие правила

- Шапка шторки и поведение detail-шторок быстрого создания — в `docs/agents/features/quick-add.md`.
- UI экрана поиска и шторок фильтров — в `docs/agents/features/search.md`.
- UI деталей задачи — в `docs/agents/features/task-detail.md`.
- Карточки, меню и пустые состояния проектов — в `docs/agents/features/projects.md`.
