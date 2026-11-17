# Свайп от левого края для возврата назад

- Жест — pointer-свайп вправо, начавшийся у левой кромки viewport;
  работает только на вложенных экранах и только при наличии шага назад
  по истории. Спека — `docs/specs/2026-11-17-swipe-back/spec.md`.

## Область

- `SwipeBackLayer` (`app/components/layout/swipe-back-layer.tsx`)
  монтируется в `app/routes/_app.tsx` внутри `AuthGate` и оборачивает
  `Outlet`; слушатели `pointerdown`/`pointermove`/`pointerup`/
  `pointercancel` и `window.blur` навешиваются в `useEffect`, состояние
  жеста — `useRef`, не Zustand.
- `SwipeBackIndicator` (`app/components/layout/swipe-back-indicator.tsx`) —
  презентационная плашка; на SSR и до `useEffect` индикатор не
  рендерится, дети рендерятся как обычно.
- `app/lib/ui/swipe-back.ts` — константы, проверка маршрута/оверлея и
  чистая state machine (`idle | pending | active`); DOM, `motion` и
  навигация остаются в слое. Новых зависимостей нет (`motion` 14 уже
  есть).

## Когда работает

- Только на вложенных маршрутах: `isSwipeBackRoute` возвращает `true`
  для любого пути, кроме `/`, `/tasks`, `/tasks/search`,
  `/tasks/projects`.
- `shouldGoBack(window.history.state)` — `history.state.idx > 0`, то есть
  есть шаг назад.
- Открытых оверлеев нет: `isSwipeBackOverlayOpen(document)` не находит
  `[role="dialog"][aria-modal="true"]`, `[role="listbox"]` и
  `[role="menu"]`.
- `pointerdown` — primary-указатель типа `touch` или `pen`, старт в зоне
  `clientX <= 24px` (`SWIPE_BACK_EDGE_PX`); мышь и desktop не
  поддерживаются.
- Активация: `dx >= 8px` и `dx > |dy| * 1.25`; до этого жест в `pending`,
  индикатор не показывается. Проверки маршрута, истории и оверлея
  повторяются на `pointerup`.
- `preventDefault` не вызывается. Глобально на `html` задан
  `touch-action: pan-y pinch-zoom`: вертикальный скролл и pinch-zoom
  работают, а горизонтальный пан не забирается браузером как нативный
  жест, поэтому pointer-события не прерываются `pointercancel`.
  Горизонтальные скроллеры помечены `touch-pan-x`.

## Когда не работает

- `/`, `/tasks`, `/tasks/search`, `/tasks/projects` — корневые сегменты
  без свайпа; нативная Telegram `BackButton` там тоже не показывается.
- `idx = 0` (прямой deep link) — свайпа нет; нативная `BackButton` ведёт
  по существующему fallback.
- Любой открытый
  `[role="dialog"][aria-modal="true"], [role="listbox"], [role="menu"]`
  (модалки, шторки, `SelectField`, `RepeatMenu`, меню проекта) блокирует
  новый жест, включая exit-анимацию оверлея; если оверлей появился в
  середине жеста, `pointerup` не навигирует и индикатор скрывается.
- Error-экраны `_app` заменяют layout, поэтому свайпа на них нет.

## Пороги

| Константа | Значение | Назначение |
| --- | --- | --- |
| `SWIPE_BACK_EDGE_PX` | 24px | стартовая зона от левого края |
| `SWIPE_BACK_ACTIVATE_PX` | 8px | минимальный `dx` до появления индикатора |
| `SWIPE_BACK_CANCEL_PX` | 12px | `dy`, после которого `pending` отменяется |
| `SWIPE_BACK_PROGRESS_PX` | 96px | `dx` полного прогресса: `clamp(dx / 96, 0, 1)` |
| `SWIPE_BACK_TRIGGER_PX` | 72px | порог срабатывания по расстоянию |
| `SWIPE_BACK_FLICK_PX` | 32px | минимальный `dx` для флика |
| `SWIPE_BACK_FLICK_VELOCITY` | 0.5 px/ms | порог скорости флика |

- В `pending` жест отменяется при `dx < 0` и при `|dy| >= 12px` вместе с
  `|dy| > dx` (вертикальная прокрутка или движение влево). В `active`
  прогресс — `dx / 96`; если палец возвращается левее, прогресс — 0.
- `pointerup` возвращает `trigger`, если `distance >= 72px` или
  `distance >= 32px` и `distance / max(elapsedMs, 1) >= 0.5 px/ms`.

## Возврат

- На `pointerup` при `trigger` и повторной успешной проверке условий —
  `haptics.selection()` и один `navigate(-1)` на жест; повторный
  `pointerup`/`pointercancel` навигацию не дублирует.
- `pointercancel` текущего pointer, `window.blur` и смена `pathname`
  сбрасывают жест и прячут индикатор; события чужого `pointerId`
  игнорируются.
- Контент, нижняя навигация и FAB не двигаются: во время жеста
  анимируется только индикатор.

## Индикатор

- Fixed-слой `z-30` (выше нижней навигации `z-20`, ниже модалок `z-50` и
  поповеров `z-[60]`), `pointer-events-none`, `aria-hidden`, слева по
  центру: `top: 50%`, `-translate-y-1/2`, `left: 0` плюс
  `padding-left: var(--app-inset-left)`.
- Плашка `44×44` (`size-11`), `rounded-full bg-app-icon-button
  text-app-icon`, внутри `chevron-left.svg` `24×24` через `AssetIcon`;
  новых цветов и `dark:` нет.
- Появление от прогресса: `opacity` 0→1, `scale` 0.8→1, `x` −16px→0;
  исчезновение — `animate(progress, 0)` за ~160ms `easeOut`.
- При `prefers-reduced-motion` (`useReducedMotion`) `scale = 1` и `x = 0`,
  остаётся только `opacity`.

## Ограничения

- Системный back-жест Android может перехватить касание у самой кромки;
  стартовую зону 24px проверять вручную в Telegram Android. На iOS также
  проверить в Telegram, а не в обычном Safari.
- Браузерный edge-swipe (Safari) вне Telegram может конкурировать с
  жестом; в Mini App навигация контролируется приложением.
- Новые модалки, шторки и поповеры обязаны иметь `role="dialog"
  aria-modal="true"`, `role="listbox"` или `role="menu"`, иначе свайп не
  увидит открытый оверлей.
- Горизонтальных скроллеров на вложенных экранах сейчас нет
  (`overflow-x-auto` есть в чипах быстрого создания на главной и в
  панели фильтров `/tasks/search`; оба помечены `touch-pan-x`). Новые
  горизонтальные скроллеры обязаны иметь `touch-pan-x` (или
  `touch-action: pan-x`), иначе глобальный `touch-action: pan-y` не даст
  им прокручиваться. `data-swipe-back-ignore` не реализован.

## Проверки

```bash
npm test
npm run typecheck
npm run build
```

- Автотесты — `app/lib/ui/swipe-back.test.ts` (пороги, маршруты,
  оверлеи, state machine), `app/components/layout/swipe-back-indicator.test.ts`
  (SSR-разметка) и `app/components/layout/swipe-back-layer.test.ts`
  (дети рендерятся, индикатора до mount нет).
- Ручные проверки — раздел «Свайп назад» в `docs/agents/qa.md`; SSR
  `curl -s http://localhost:3000/tasks/42` не содержит
  `bg-app-icon-button`.

## Связанные общие правила

- Каркас, safe-area и нижняя навигация — в `docs/agents/ui.md`.
- Нативная Telegram `BackButton` — в `docs/agents/telegram.md`.
