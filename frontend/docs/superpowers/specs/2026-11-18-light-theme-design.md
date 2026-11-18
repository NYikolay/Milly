# Светлая тема по умолчанию и аккуратный рефреш её палитры

Дата: 2026-11-18

## Интент

Сейчас `FORCED_APP_THEME = "dark"` принудительно включает тёмную тему даже
тогда, когда Telegram Mini App отдаёт `colorScheme = "light"`. Нужно
включить светлую тему по системе Telegram (в браузере — по
`prefers-color-scheme`) и довести светлую палитру до аккуратного вида.
Тёмная палитра, логика и вёрстка не меняются.

## Цели

- Тема выбирается из `Telegram.WebApp.colorScheme`; вне Telegram — из
  `prefers-color-scheme`. Принудительное тёмное значение удаляется.
- `data-app-theme` выставляется inline-скриптом в `<head>` до гидратации;
  SSR не фиксирует тему.
- Светлая палитра остаётся в текущей iOS-подобной структуре, но получает
  читаемый вторичный текст, различимые треки, мягкие активные обводки,
  спокойные success/warning и светлые тени.
- Тёмные значения существующих токенов остаются байт-в-байт прежними.
  Для теней и служебных цветов, которые раньше были захардкожены под
  тёмную тему, вводятся парные токены с точными текущими dark-значениями.

## Не-цели

- Не менять вёрстку, размеры, радиусы, отступы, структуру компонентов и
  поведение экранов.
- Не менять тёмную палитру и её визуальные значения.
- Не брать цвета из `themeParams` Telegram и не перекрашивать бренд.
- Не менять Telegram chrome: `setHeaderColor`/`setBackgroundColor`
  продолжают получать `--app-bg`.
- Новых зависимостей нет.

## Рассмотренные варианты

- **A. Аккуратный рефреш текущей светлой палитры** — выбран. Сохраняет
  узнаваемость, минимальный риск, тёмная тема не затрагивается.
- **B. Светлая тема из `themeParams` Telegram** — отклонён: теряется
  айдентика Milly, вид зависит от темы Telegram и расходится со спеками.
- **C. Новая светлая айдентика вокруг голубого логотипа** — отклонён:
  light- и dark-акценты разойдутся, вырастет объём изменений.

## Решение

### 1. Выбор темы

- Удалить `app/lib/theme.ts` и `FORCED_APP_THEME`.
- `root.tsx`: не задавать `data-app-theme` в SSR-разметке; inline-скрипт
  ставит `app.colorScheme` в Telegram и `prefers-color-scheme` в браузере.
- `telegram-provider.tsx`: `resolveAppTheme` удаляется; `applyTheme`
  выставляет `app.colorScheme`, браузерный fallback — `dark`/`light` по
  `matchMedia`.
- Watchdog не меняется: он уже читает `data-app-theme` с fallback на
  `prefers-color-scheme`.

### 2. Светлые токены

Меняются только значения в `:root`:

| Токен | Было | Станет |
| --- | --- | --- |
| `app-text-secondary` | `#AAAAAA` | `#7A7D83` |
| `app-hint` | `#A2ACB0` | `#8A9499` |
| `app-stroke-active` | `#31373F` | `#C7C7CC` |
| `app-track` | `#F2F2F7` | `#EAEAF0` |
| `app-progress-track` | `#F2F2F7` | `#EAEAF0` |
| `app-tab-inactive` | `#323234` | `rgba(60, 60, 67, 0.6)` |
| `app-nav-bg` | `rgba(255, 255, 255, 0.62)` | `rgba(255, 255, 255, 0.72)` |
| `app-nav-shadow` | `0 10px 30px rgba(15, 23, 42, 0.1)` | `0 10px 30px rgba(15, 23, 42, 0.08)` |
| `app-success` | `#31D158` | `#22A34A` |
| `app-warning` | `#FFD21E` | `#D99A00` |
| `app-toast-success-glow` | `rgba(50, 229, 94, 0.12)` | `rgba(34, 163, 74, 0.1)` |
| `app-toast-warning-glow` | `rgba(255, 212, 38, 0.11)` | `rgba(217, 154, 0, 0.12)` |
| `app-toast-error-glow` | `rgba(229, 57, 53, 0.13)` | `rgba(229, 57, 53, 0.1)` |

Без изменений: `app-bg #F2F2F7`, `app-card #FFFFFF`, `app-text #303033`,
`app-input-hint #707579`, `app-stroke #E9E9EE`, `app-accent #007AFF`,
`app-accent-soft #EAF3FF`, `app-destructive #E53935`, `app-icon #212121`,
`app-skeleton-*`, `app-divider/separator`, `app-icon-button`, `app-avatar-ring`.

### 3. Парные токены для светлых теней и служебных цветов

Добавляются в `:root` и `:root[data-app-theme="dark"]`:

| Токен | Light | Dark (текущее значение) |
| --- | --- | --- |
| `app-faint` | `#C7C7CC` | `#2E2E30` |
| `app-calendar-cell-bg` | `#F2F2F7` | `rgba(46, 46, 48, 0.4)` |
| `app-calendar-cell-border` | `#E9E9EE` | `rgba(46, 46, 48, 0.5)` |
| `app-calendar-shadow` | `0 0 33px 13px rgba(15, 23, 42, 0.06)` | `0 0 33px 13px rgba(56, 56, 56, 0.25)` |
| `app-calendar-cell-shadow` | `0 0 4px 1px rgba(15, 23, 42, 0.05)` | `0 0 4px 1px rgba(56, 56, 56, 0.25)` |
| `app-popover-shadow` | `0 12px 40px rgba(15, 23, 42, 0.16)` | `0 12px 40px rgba(0, 0, 0, 0.25)` |
| `app-toast-shadow` | три слоя `rgba(15, 23, 42, 0.10/0.08/0.08)` | текущие три чёрных слоя |

Смысл: в светлой теме убираются серые «ореолы» тёмных теней, а в тёмной
значения остаются прежними. `app-faint` заменяет `text-app-stroke` только
у дат вне месяца; `app-calendar-cell-*` — только у невыбранных плашек
быстрого календаря.

### 4. Точечные замены

- `quick-calendar.tsx`: внешняя тень карточки → `var(--app-calendar-shadow)`,
  тень плашки → `var(--app-calendar-cell-shadow)`, невыбранные плашки →
  `bg-app-calendar-cell-bg` / `border-app-calendar-cell-border`.
- `calendar.tsx`: даты вне месяца → `text-app-faint`.
- `repeat-menu.tsx`, `select-field.tsx`: inline `boxShadow` →
  `var(--app-popover-shadow)`.
- `app-toaster.tsx`: класс тени → `shadow-[var(--app-toast-shadow)]`.

## Область изменений

- `app/app.css` — значения light-токенов, новые парные токены и
  `@theme inline`-маппинги.
- `app/root.tsx`, `app/providers/telegram-provider.tsx`,
  удаление `app/lib/theme.ts`.
- `app/components/tasks/search/quick-calendar.tsx`,
  `app/components/tasks/quick-add/calendar.tsx`,
  `app/components/tasks/schedule/repeat-menu.tsx`,
  `app/components/ui/select-field.tsx`,
  `app/components/ui/app-toaster.tsx`.
- `app/app-css.test.ts` — тесты на light-токены и неизменность dark.
- `docs/agents/ui.md`, `docs/agents/qa.md`, `AGENTS.md` — актуальное
  описание темы и ручных проверок.

## Проверка

- `npm test`, `npm run typecheck`, `npm run build`.
- SSR-ответы: скелетоны не изменились, форма/значения не протекают.
- Ручная проверка в браузере: светлая тема по теме ОС, переключение ОС
  переключает приложение; в Telegram — по `colorScheme`, переключение
  темы Telegram применяется без перезагрузки.
- В light проверить список задач, детали, поиск с быстрым календарём,
  проекты, шторки и тосты; в dark — визуальная регрессия отсутствует.
