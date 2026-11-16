# Milly — автоматический fullscreen Mini App (SDD Specification)

**Статус:** draft for approval
**Дата:** 2026-11-12
**Область:** `frontend/`
**API:** Telegram WebApp API 8.0+ (`requestFullscreen`, `isFullscreen`,
`fullscreenChanged`, `fullscreenFailed`).

**Связанные документы:** `docs/agents/telegram.md`,
`.opencode/skills/telegram-mini-apps/references/ui.md`.

## 1. Контекст и цель

`TelegramProvider` уже вызывает `ready()` и `expand()`, слушает
`fullscreenChanged` и держит `isFullscreen` в контексте, а `AppShell`
применяет `--app-inset-*` из safe area. `requestFullscreen()` при этом
нигде не вызывается, поэтому Mini App открывается в обычном expanded-
режиме.

Цель: при открытии Mini App в Telegram автоматически переходить в
полноэкранный режим на клиентах с Bot API 8.0+, не показывая
пользователю ошибок и сохраняя текущий expanded-режим как fallback.

## 2. Цели

- При старте, после `ready()`, запрашивать `requestFullscreen()` при
  Bot API 8.0+ и реальном Telegram-окружении.
- Если fullscreen недоступен (`UNSUPPORTED`) или запрос не удался —
  оставаться в expanded-режиме через `expand()`.
- Не добавлять пользовательских кнопок, настроек и новых экранов.
- Сохранить текущую работу с insets, `viewportStableHeight`, темой и
  `setHeaderColor()` без изменений.

## 3. Не-цели

- Ручной выход из fullscreen или переключатель режима в UI.
- `lockOrientation()` и другие API 8.0, не связанные с fullscreen.
- Изменения в браузерном (не-Telegram) режиме.
- Настройки BotFather.

## 4. Рассмотренные подходы

1. **Автоматически при старте (выбран).** `requestFullscreen()` в
   `TelegramProvider` после `ready()`, гейт по версии 8.0+. Минимум
   кода, ровно требуемое поведение; на старых клиентах остаётся
   expanded.
2. **По кнопке.** Явное действие пользователя, но добавляет UI и не
   даёт «открывается сразу».
3. **Гибрид.** Автозапрос плюс подсказка/кнопка при неудаче. Сложнее и
   для текущей задачи избыточно.

## 5. Решение

1. Новый helper `app/lib/telegram/fullscreen.ts`:
   - `requestFullscreenOnLaunch(app)`: возвращает `true`, если запрос
     отправлен; гейты — `isTelegramEnvironment(app)`,
     `supportsVersion("8.0", app)`, `!app.isFullscreen` и наличие
     `app.requestFullscreen`. Вызывает метод без `.catch()` (он не
     возвращает promise).
2. `TelegramProvider` (эффект монтирования, после `ready()`):
   - если helper вернул `true` — не вызывать `expand()` сразу;
   - если `false` — текущее поведение: `expand()`, когда
     `!app.isExpanded`;
   - добавить обработчик `fullscreenFailed`, который вызывает
     `app.expand()`, если приложение не expanded (fallback при
     `UNSUPPORTED`).
   - `fullscreenChanged` уже обновляет layout; изменения не нужны.
3. Тест `app/lib/telegram/fullscreen.test.ts` на фейковом `TelegramWebApp`:
   запрос при 8.0+, отсутствие запроса на 7.10, в не-Telegram
   окружении, при `isFullscreen` и при отсутствии метода.
4. Обновить `docs/agents/telegram.md`: автозапрос fullscreen при
   старте, fallback на expanded, gate 8.0+, transparent header
   компенсируется существующим `setHeaderColor()`.

## 6. Что остаётся исполнителю

- Порядок вызовов и точное место вставки в провайдере.
- Форма helper и фейков в тесте.
- Проверка, что нижние шторки, BackButton и клавиатура ведут себя так
  же в fullscreen (ручная проверка в Telegram).

## 7. Проверка

- `npm test`, `npm run typecheck`, `npm run build`.
- Ручная проверка в Telegram iOS/Android/Desktop: приложение
  открывается fullscreen; при отказе — expanded; insets и нижние
  панели не смещаются; тема и статус-бар читаемы.
