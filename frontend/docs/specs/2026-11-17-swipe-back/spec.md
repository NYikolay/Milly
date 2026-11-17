# Milly — свайп от левого края для возврата назад (SDD Specification)

**Статус:** draft for approval
**Дата:** 2026-11-17
**Область:** `frontend/`: слой жеста в layout `_app.tsx`,
презентационный индикатор, чистые помощники распознавания жеста, тесты и
`docs/agents/`.
**API:** нет. Backend, OpenAPI и `docs/api.md` не меняются.
**Figma:** новых фреймов нет. Визуальный референс — приложенный скриншот:
круглая тёмная плашка со стрелкой `chevron-left` у левого края. Точные
размеры и отступ сверяются на ручной проверке в Telegram.
**Связанные спецификации:**
`docs/specs/2026-11-02-home-dashboard/spec.md`,
`docs/specs/2026-11-08-task-detail/spec.md`,
`docs/specs/2026-11-10-projects-list-archive/spec.md`,
`docs/specs/2026-11-11-task-project-editing/spec.md`,
`docs/specs/2026-11-09-task-due-modal/spec.md`,
`docs/agents/structure.md`, `docs/agents/ui.md`,
`docs/agents/telegram.md`, `docs/agents/qa.md`.

## 1. Контекст и цель

Сейчас вернуться на шаг назад можно только нативной Telegram
`BackButton` (Bot API 6.1+) на вложенных экранах; на главной и корневых
сегментах `/tasks`, `/tasks/search`, `/tasks/projects` кнопки нет.
В мобильных приложениях привычен ещё один способ — интерактивный свайп
от левого края. Нужен тот же жест в Mini App: потянуть от левого края
вправо, увидеть плавно появляющуюся круглую стрелку, отпустить — вернуться
на шаг назад по истории.

Цель:

1. iOS-подобный edge-swipe от левого края: палец движется вправо,
   индикатор расположен у левого края по центру экрана.
2. Контент не двигается: во время жеста анимируется только индикатор.
3. Жест не работает на главной `/` и корневых сегментах `/tasks`,
   `/tasks/search`, `/tasks/projects`.
4. Жест не работает, пока открыта любая модалка, шторка или поповер.
5. Возврат — строго на шаг назад по истории; если шага нет (deep link,
   `history.state.idx = 0`), жест не активируется.
6. Появление, отмена и завершение индикатора — плавные; при
   `prefers-reduced-motion` — только opacity, без scale/translate.

## 2. Термины и рамки

- **Свайп назад** — pointer-жест типа `touch`/`pen`, начавшийся в левой
  зоне viewport (`clientX <= 40px`) и ушедший вправо. Это не «свайп
  влево»: палец движется вправо, стрелка указывает влево. Направление
  выбрано как в iOS/Telegram iOS и совпадает с референсом.
- **Вложенный экран** — любой маршрут, кроме `/`, `/tasks`,
  `/tasks/search`, `/tasks/projects`.
- **Оверлей** — открытые `[role="dialog"][aria-modal="true"]`
  (`Modal`/`BottomSheet`), `[role="listbox"]` (`SelectField`,
  `RepeatMenu`) и `[role="menu"]` (`ProjectActionsMenu`).
- **История** — `window.history.state.idx > 0`, существующий помощник
  `shouldGoBack` (`app/lib/errors/navigation.ts`).

## 3. Пользовательские сценарии

1. Пользователь на `/tasks/:id` тянет от левого края вправо. С ~8px
   движения плавно проявляется круглая тёмная плашка со стрелкой и один
   раз играет лёгкая вибрация; к 96px она полностью видна и достигает
   конечного масштаба. Плашка остаётся видимой, пока палец на экране.
   Отпускает за порогом — возвращается на предыдущий экран по истории.
2. Тянет меньше порога и отпускает — индикатор плавно исчезает,
   навигации нет. Возвращает палец к точке старта, но не дальше −16px, —
   плашка остаётся видимой.
3. Тянет по диагонали или вертикально — жест не активируется, страница
   прокручивается как обычно; вертикальный скролл не блокируется.
4. Ведёт палец влево больше 16px от старта — жест отменяется, плашка
   гаснет, навигации нет.
5. Открыта шторка, модалка или поповер — свайп не активируется; после
   закрытия снова работает.
6. На `/`, `/tasks`, `/tasks/search`, `/tasks/projects` свайп не
   активируется.
7. Deep link `/tasks/42` (`idx = 0`) — свайп не активируется; нативная
   `BackButton` по-прежнему ведёт на `/tasks`.
8. `prefers-reduced-motion` — индикатор только проявляется и исчезает по
   opacity, без scale/translate.
9. Быстрый короткий флик (≥32px) с высокой скоростью — срабатывает, даже
   если пользователь не дотянул до 72px.
10. Обычный тап, скролл и нажатия у левого края работают как раньше:
    жест не перехватывает клики и не блокирует прокрутку.

## 4. Функциональные требования

### FR-1. Область действия

Жест активен только при одновременном выполнении условий:

- `isSwipeBackRoute(window.location.pathname)` — путь не входит в
  `SWIPE_BACK_TOP_LEVEL_PATHS = ["/", "/tasks", "/tasks/search",
  "/tasks/projects"]`;
- `shouldGoBack(window.history.state)` — есть шаг назад;
- `isSwipeBackOverlayOpen(document)` — нет открытых оверлеев;
- `event.pointerType === "touch" || event.pointerType === "pen"`;
- `event.isPrimary === true`;
- `event.clientX <= SWIPE_BACK_EDGE_PX` (40px).

Проверки выполняются на `pointerdown` и повторно на `pointerup`:
пользователь мог открыть модалку или сменить маршрут за время жеста.

На `/`, `/tasks`, `/tasks/search`, `/tasks/projects` и при `idx = 0`
жест не показывается. Нативная Telegram `BackButton` и её обработчики не
меняются.

Error-экраны `_app` (`ErrorBoundary`) заменяют layout, поэтому на них
жеста нет; у них есть собственные кнопки возврата. Это вне scope.

### FR-2. Распознавание и отмена

- `pointerdown` переводит жест в состояние `pending`; до 8px движения
  индикатор не показывается.
- Активация: `dx >= 8` и `dx > |dy| * 1.25`.
- Отмена в `pending`: `dx < 0` или (`|dy| >= 12` и `|dy| > dx`) — это
  вертикальная прокрутка или движение влево.
- В `active` сырой прогресс: `progress = clamp(dx / 96, 0, 1)`;
  отображаемый прогресс — `max(0.7, progress)`. Если палец возвращается
  к точке старта, плашка не гаснет.
- Отмена в `active`: `dx <= -16px` — состояние сбрасывается, плашка
  плавно исчезает, навигации нет; до отпускания жест игнорируется.
- `pointercancel` текущего pointer, `window.blur`, смена `pathname` —
  сброс и анимация исчезновения; `pointerup`/`pointermove` от другого
  `pointerId` игнорируются.
- На `html` задан `touch-action: pan-y pinch-zoom`, чтобы браузер не
  забирал горизонтальный пан как нативный жест; вертикальный скролл и
  pinch-zoom сохраняются. Для активного горизонтального жеста слой
  вешает непассивный `touchmove`-страж и вызывает `preventDefault()`
  только по `shouldPreventSwipeBackTouchMove` (горизонтальный `pending`
  или `active` с `dx > -16px`). Вертикальный скролл и тапы не
  блокируются. Горизонтальные скроллеры используют `touch-pan-x`.

### FR-3. Порог срабатывания и возврат

- `shouldTriggerSwipeBack(distance, elapsedMs)` возвращает `true`, если:
  - `distance >= 72`; или
  - `distance >= 32` и `distance / max(elapsedMs, 1) >= 0.5 px/ms`.
- На переходе `pending → active`: один `haptics.impact("light")` на жест.
- На `pointerup` при `trigger` и повторной успешной проверке FR-1:
  `haptics.selection()` и `navigate(-1)` (React Router).
- Иначе индикатор плавно исчезает, навигации нет.
- Навигация выполняется один раз на жест; повторный `pointerup` или
  `pointercancel` не дублирует `navigate(-1)`.

### FR-4. Индикатор

- Fixed-слой: `pointer-events-none`, `aria-hidden="true"`, `z-30`
  (выше нижней навигации `z-20`, ниже модалок `z-50` и поповеров
  `z-[60]`).
- Позиция: у левого края (`left: 0` + `padding-left:
  var(--app-inset-left)`), вертикально по центру viewport (`top: 50%`,
  `-translate-y-1/2`).
- Внешний вид: круглая плашка `size-11` (44px), `rounded-full`,
  `bg-app-icon-button`, `text-app-icon`, внутри `chevron-left.svg` 24×24
  через `AssetIcon`. Новых цветов, `dark:` и хардкода нет.
- Анимация:
  - `opacity` — от 0 до 1 по отображаемому `progress`, но не ниже 0.7
    при активном жесте;
  - `scale` — 0.8 → 1;
  - `translateX` — −16px → 0;
  - на отпускании/отмене — `animate(progress, 0)` за ~160ms `easeOut`;
  - при `useReducedMotion()` `scale = 1`, `x = 0`; допускается только
    изменение opacity.
- Индикатор не является кнопкой и не перехватывает тапы.

### FR-5. Оверлеи

- Оверлей определяется в DOM по селектору
  `[role="dialog"][aria-modal="true"], [role="listbox"], [role="menu"]`.
- Пока оверлей присутствует в DOM (включая exit-анимацию `Modal` через
  `AnimatePresence`), новый жест не начинается.
- Поповеры `SelectField`, `RepeatMenu`, `ProjectActionsMenu` блокируют
  жест так же, как модалки; их собственные outside-close обработчики не
  меняются.
- Если оверлей появился в середине жеста, `pointerup` не навигирует,
  индикатор скрывается.

### FR-6. SSR, гидратация и платформа

- `SwipeBackLayer` монтируется в `_app.tsx` внутри `AuthGate` и
  оборачивает `<Outlet />`.
- На SSR и до `useEffect` индикатор не рендерится; дети рендерятся как
  обычно (паттерн `Modal`/`AppToaster`).
- Доступ к `window`/`document` — только внутри обработчиков и эффектов;
  на верхнем уровне модулей его нет.
- `MotionConfig reducedMotion="user"` уже включён в `AppProviders`.
- Жест не использует Telegram API и одинаково работает в браузере и
  Mini App. Системный back-жест Android может перехватить касание у
  самой кромки — это ограничение ОС, проверяется вручную.

### FR-7. Архитектура

- Новых зависимостей нет. `motion` 14 уже есть; `motion/react`
  используется для `useMotionValue`, `useTransform` и `animate`.
- Новый чистый модуль `app/lib/ui/swipe-back.ts`: константы, проверка
  маршрута/оверлея и state machine.
- Новые компоненты:
  - `app/components/layout/swipe-back-layer.tsx` — DOM-слушатели,
    motion values, навигация;
  - `app/components/layout/swipe-back-indicator.tsx` — презентационная
    плашка.
- `_app.tsx`: `AuthGate > SwipeBackLayer > Outlet`.
- Состояние жеста — `useRef`, не Zustand: это эфемерное UI-состояние
  одного слоя.
- `Modal`, поповеры и существующие экраны не меняются.

## 5. Константы и чистые помощники

| Имя | Значение | Назначение |
| --- | --- | --- |
| `SWIPE_BACK_EDGE_PX` | 40 | стартовая зона от левого края |
| `SWIPE_BACK_ACTIVATE_PX` | 8 | минимальный dx для активации |
| `SWIPE_BACK_CANCEL_PX` | 12 | минимальный dy для отмены в pending |
| `SWIPE_BACK_REVERSE_CANCEL_PX` | 16 | обратный dx для отмены в active |
| `SWIPE_BACK_HORIZONTAL_RATIO` | 1.25 | горизонтальная доминанта активации |
| `SWIPE_BACK_PROGRESS_PX` | 96 | dx полного прогресса индикатора |
| `SWIPE_BACK_INDICATOR_MIN_PROGRESS` | 0.7 | минимум отображаемого прогресса |
| `SWIPE_BACK_TRIGGER_PX` | 72 | порог по расстоянию |
| `SWIPE_BACK_FLICK_PX` | 32 | минимальный dx для флика |
| `SWIPE_BACK_FLICK_VELOCITY` | 0.5 px/ms | порог скорости флика |
| `SWIPE_BACK_TOP_LEVEL_PATHS` | `/`, `/tasks`, `/tasks/search`, `/tasks/projects` | где жест выключен |
| `SWIPE_BACK_OVERLAY_SELECTOR` | `[role="dialog"][aria-modal="true"], [role="listbox"], [role="menu"]` | блокирующие оверлеи |

- `isSwipeBackStart(clientX: number): boolean`.
- `isSwipeBackRoute(pathname: string): boolean`.
- `isSwipeBackOverlayOpen(root: Pick<ParentNode, "querySelector"> | null):
  boolean`.
- `swipeBackProgress(distance: number): number`.
- `swipeBackIndicatorProgress(progress: number): number` — не ниже 0.7,
  не выше 1.
- `didSwipeBackActivate(previous, next): boolean` — переход в `active`
  для вибрации.
- `shouldPreventSwipeBackTouchMove(gesture, x, y): boolean` — можно ли
  гасить нативный скролл на `touchmove`.
- `shouldDetachSwipeBackScrollGuard(gesture): boolean` — снимать ли
  `touchmove`-страж (только при уходе в `idle`).
- `shouldTriggerSwipeBack(distance: number, elapsedMs: number): boolean`.
- `startSwipeBack(pointerId, x, y, now)`,
  `moveSwipeBack(gesture, pointerId, x, y)`,
  `releaseSwipeBack(gesture, pointerId, x, y, now)`,
  `cancelSwipeBack()` — state machine с фазами `idle | pending | active`;
  `progress` хранится в состоянии.
- `releaseSwipeBack` возвращает `{ gesture, trigger }`; `trigger`
  считается по финальным координатам и времени.

Типы:

```ts
export type SwipeBackPhase = "idle" | "pending" | "active";

export interface SwipeBackGesture {
  phase: SwipeBackPhase;
  pointerId: number;
  startX: number;
  startY: number;
  startedAt: number;
  progress: number;
}
```

## 6. Не-цели

- Не двигать контент, нижнюю навигацию, FAB и не делать parallax.
- Не добавлять свайп на главную и корневые сегменты.
- Не заменять и не дублировать нативную Telegram `BackButton`.
- Не реализовывать свайп для мыши и desktop.
- Не менять `Modal`, `BottomSheet` и поповеры.
- Не добавлять библиотеки жестов (`react-swipeable`,
  `@use-gesture/react`, `vaul` и т. п.).
- Не делать свайп-навигацию вперёд.
- Не менять backend/API и occurrence-маршруты.

## 7. Тесты

- `app/lib/ui/swipe-back.test.ts`:
  - маршруты: top-level выключены, вложенные включены;
  - оверлеи: dialog/listbox/menu блокируют, `null` и пустой root — нет;
  - state machine: `pending → active` при горизонтали, отмена при
    вертикали/влево, clamp прогресса, release по расстоянию и флику,
    повторный release/cancel, чужой `pointerId`;
  - точные пороги констант.
- `app/components/layout/swipe-back-indicator.test.ts` — SSR-разметка:
  `size-11`, `bg-app-icon-button`, `text-app-icon`, `aria-hidden`,
  mask-иконка.
- `app/components/layout/swipe-back-layer.test.ts` — SSR с memory router:
  дети рендерятся, индикатор до mount отсутствует.
- `npm test`, `npm run typecheck`, `npm run build`.
- Ручные проверки — раздел в `docs/agents/qa.md`.

## 8. Документация

- Новый `docs/agents/features/swipe-back.md`: поведение, маршруты,
  константы, файлы, ограничения платформ.
- `AGENTS.md`: строка в таблице features, quick map и инвариант.
- `docs/agents/structure.md`: `swipe-back-layer.tsx` и
  `swipe-back-indicator.tsx`.
- `docs/agents/ui.md`: индикатор, токены, z-index, reduced motion,
  требование к ролям новых оверлеев.
- `docs/agents/qa.md`: сценарии iOS/Android, оверлеи, reduced motion,
  deep link, тапы и прокрутка у левого края.

## 9. Связь с существующими спецификациями

- `docs/specs/2026-11-02-home-dashboard/spec.md` — главная остаётся без
  back-жеста.
- `docs/specs/2026-11-10-projects-list-archive/spec.md` и
  `docs/specs/2026-11-11-task-project-editing/spec.md` — вложенные
  экраны проектов получают свайп; на `/tasks/projects` его нет.
- `docs/specs/2026-11-08-task-detail/spec.md` — `/tasks/:id`,
  `/tasks/:id/edit`, occurrence-маршруты получают свайп; нативная
  `BackButton` сохраняется.
- `docs/specs/2026-11-09-task-due-modal/spec.md` — шторки блокируют
  жест; после закрытия жест снова доступен.
- `docs/agents/telegram.md` — `BackButton`, fullscreen и
  `disableVerticalSwipes` не меняются.

## 10. Принятые решения

- Направление — от левого края вправо (iOS/Telegram iOS), несмотря на
  формулировку «свайп влево»: стрелка у левого края и нативное поведение.
- Только вложенные экраны; корневые сегменты ведут себя как таб-руты.
- Контент не двигается; анимируется только индикатор.
- Индикатор — слева по центру.
- Кастомный hook + `motion`, без новой библиотеки.
- Свайп требует реальной истории; fallback нативной `BackButton` не
  дублируется.
- Блокируются все оверлеи, включая поповеры, а не только `Modal`.

## 11. Риски и смягчение

- Системный back-жест Android может перехватывать кромку: стартовая зона
  40px, ручная проверка в Telegram Android; если ОС всегда перехватывает,
  фича остаётся доступной на iOS и через нативную `BackButton`.
- На iOS WebKit может принять диагональный свайп за скролл и прислать
  `pointercancel`. `touchmove`-страж гасит нативный скролл для
  горизонтального жеста, но не защищает от системного edge-жеста; это
  проверяется вручную в Telegram на реальном устройстве.
- Горизонтальных скроллеров на вложенных экранах сейчас нет
  (`overflow-x-auto` есть только на главной и `/tasks/search`, где свайп
  выключен). Если такие появятся на вложенном экране, добавить
  `data-swipe-back-ignore` и исключение в обработчике.
- Оверлеи определяются по DOM-ролям; новые оверлеи обязаны иметь
  `role="dialog"/"listbox"/"menu"` — зафиксировать в `docs/agents/ui.md`.
- Браузерный edge-swipe (Safari) может конкурировать с жестом вне
  Telegram; в Mini App навигация контролируется приложением. Проверять
  в Telegram, не в обычном Safari.
- Свайп, начатый на интерактивной строке (`/tasks/:id/priority`,
  `/tasks/:id/project`, `/tasks/:id/labels`), не должен после возврата
  дополнительно выбирать эту строку: браузеры обычно подавляют `click`
  после горизонтального drag, но это проверяется вручную; при
  необходимости после сработавшего жеста подавить ближайший `click`
  capture-обработчиком.
