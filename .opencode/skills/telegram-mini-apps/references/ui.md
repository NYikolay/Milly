# UI: Theme, Buttons, Fullscreen, Safe Areas

Source: https://core.telegram.org/bots/webapps (reviewed 2026-10-29).

## Bootstrap

Load the script before any app code:

```html
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <link rel="stylesheet" href="/app.css">
</head>
<body>
  <div id="app"></div>
  <script type="module" src="/app.js"></script>
</body>
</html>
```

```js
const tg = window.Telegram.WebApp;
tg.ready();
tg.expand();
```

Call `ready()` as soon as the essential UI is rendered. If it is not called, the loading placeholder disappears only after the page fully loads.

## Theme

`tg.themeParams` has up to 15 optional `#RRGGBB` fields. Later fields may be absent on older clients, so always provide fallbacks.

| Field | CSS variable | Minimum version |
|---|---|---|
| `bg_color` | `--tg-theme-bg-color` | 6.0 |
| `text_color` | `--tg-theme-text-color` | 6.0 |
| `hint_color` | `--tg-theme-hint-color` | 6.0 |
| `link_color` | `--tg-theme-link-color` | 6.0 |
| `button_color` | `--tg-theme-button-color` | 6.0 |
| `button_text_color` | `--tg-theme-button-text-color` | 6.0 |
| `secondary_bg_color` | `--tg-theme-secondary-bg-color` | 6.1 |
| `header_bg_color` | `--tg-theme-header-bg-color` | 7.0 |
| `accent_text_color` | `--tg-theme-accent-text-color` | 7.0 |
| `section_bg_color` | `--tg-theme-section-bg-color` | 7.0 |
| `section_header_text_color` | `--tg-theme-section-header-text-color` | 7.0 |
| `subtitle_text_color` | `--tg-theme-subtitle-text-color` | 7.0 |
| `destructive_text_color` | `--tg-theme-destructive-text-color` | 7.0 |
| `section_separator_color` | `--tg-theme-section-separator-color` | 7.6 |
| `bottom_bar_bg_color` | `--tg-theme-bottom-bar-bg-color` | 7.10 |

`tg.colorScheme` is `"light"` or `"dark"`; it is also exposed as `var(--tg-color-scheme)`. Listen for changes:

```js
tg.onEvent('themeChanged', function () {
  document.documentElement.dataset.scheme = this.colorScheme;
  // Read this.themeParams if you need values in JS.
});
```

The docs do not document CSS fallback behavior or the injection timing of the variables. Treat all theme fields as optional and keep hardcoded fallbacks.

### Color methods

| Method | Values | Minimum version |
|---|---|---|
| `setHeaderColor(color)` | `#RRGGBB`, `bg_color`, `secondary_bg_color`; arbitrary colors since 6.9 | 6.1 |
| `setBackgroundColor(color)` | `#RRGGBB`, `bg_color`, `secondary_bg_color` | 6.1 |
| `setBottomBarColor(color)` | `#RRGGBB`, `bg_color`, `secondary_bg_color`, `bottom_bar_bg_color`; also colors the Android navigation bar | 7.10 |

In fullscreen the header is transparent, but the docs still recommend calling `setHeaderColor()` so Telegram can derive a contrasting status-bar/control color.

## Buttons

`MainButton` and `SecondaryButton` are both instances of `BottomButton` (renamed from `MainButton` in Bot API 7.10).

| Property | Type | Default | Notes |
|---|---|---|---|
| `type` | String | - | Read-only: `main` or `secondary`. |
| `text` | String | Main: `Continue`; Secondary: `Cancel` | |
| `color` | String | Main: theme `button_color`; Secondary: theme `bottom_bar_bg_color` | |
| `textColor` | String | Main: theme `button_text_color`; Secondary: theme `button_color` | |
| `isVisible` | Boolean | `false` | |
| `isActive` | Boolean | `true` | |
| `isProgressVisible` | Boolean | - | Read-only. |
| `hasShineEffect` | Boolean | `false` | Bot API 7.10+. |
| `position` | String | `left` | Secondary only; `left`, `right`, `top`, `bottom`; applies when both buttons are visible. |
| `iconCustomEmojiId` | String | - | Bot API 9.5+. |

Methods (chainable): `setText(text)`, `onClick(callback)`, `offClick(callback)`, `show()`, `hide()`, `enable()`, `disable()`, `showProgress(leaveActive)`, `hideProgress()`, `setParams(params)`.

`setParams()` uses snake_case keys:

```js
tg.MainButton.setParams({
  text: 'Pay 100 Stars',
  color: tg.themeParams.button_color,
  text_color: tg.themeParams.button_text_color,
  is_visible: true,
  is_active: true,
  has_shine_effect: true,
});
```

- The main button is hidden by default.
- `showProgress()` disables the button by default; pass `true` as `leaveActive` to keep it enabled.
- Attachment-menu launches hide the main button until the user interacts with the app.
- The docs describe `onClick`/`offClick` as aliases for `mainButtonClicked`, while the events table defines `secondaryButtonClicked` separately. For the secondary button, prefer the explicit event:

```js
tg.onEvent('secondaryButtonClicked', onCancel);
```

### BackButton

```js
if (tg.isVersionAtLeast('6.1')) {
  tg.BackButton.show();
  tg.BackButton.onClick(() => {
    // No automatic navigation is documented; route yourself.
    navigateBack();
  });
}
```

- Default `isVisible` is `false`.
- `show()`, `hide()`, `onClick()`, `offClick()`; event `backButtonClicked`.
- The docs do not document automatic navigation or history integration. Implement navigation yourself and hide the button at the root screen.

### SettingsButton

- Controls the "Settings" item in the Mini App context menu.
- Fields/methods since Bot API 7.0; event `settingsButtonClicked` since 6.1.
- The item is configured via BotFather and hidden by default.
- Use `show()`, `hide()`, `onClick()`, `offClick()`.

## Fullscreen

All fullscreen APIs are Bot API 8.0+.

```js
if (tg.isVersionAtLeast('8.0')) {
  tg.onEvent('fullscreenChanged', () => {
    document.body.classList.toggle('is-fullscreen', tg.isFullscreen);
  });
  tg.onEvent('fullscreenFailed', ({ error }) => {
    // error: "UNSUPPORTED" | "ALREADY_FULLSCREEN"
    console.warn('Fullscreen failed:', error);
  });

  tg.requestFullscreen(); // no return value is documented; do not chain .catch()
}
```

- `requestFullscreen()` and `exitFullscreen()` take no arguments; no promise or callback is documented.
- Read `tg.isFullscreen` for the current state.
- In fullscreen the header is transparent; call `setHeaderColor()` for status-bar contrast.
- The docs do not provide a per-platform fullscreen support matrix; handle `UNSUPPORTED`.

### Orientation

```js
if (tg.isVersionAtLeast('8.0')) {
  tg.lockOrientation();   // locks to the current portrait or landscape mode
  tg.unlockOrientation();
}
```

- No orientation argument is accepted; it locks the current mode.
- There is no documented orientation-change event, error, or fullscreen prerequisite.
- Read `tg.isOrientationLocked`.

## Safe areas

Bot API 8.0+ exposes two inset objects, both with `top`, `bottom`, `left`, `right` in pixels:

| Object | Meaning | CSS variables |
|---|---|---|
| `tg.safeAreaInset` | Device/system safe area (notch, navigation bar) | `--tg-safe-area-inset-*` |
| `tg.contentSafeAreaInset` | Area not covered by Telegram UI | `--tg-content-safe-area-inset-*` |

Events: `safeAreaChanged`, `contentSafeAreaChanged` (no payload; read the corresponding property). The docs recommend respecting both, especially in fullscreen. They do not prescribe how to combine them; summing them is an implementation choice.

```js
tg.onEvent('safeAreaChanged', () => applyInsets());
tg.onEvent('contentSafeAreaChanged', () => applyInsets());

function applyInsets() {
  const root = document.documentElement;
  const a = tg.safeAreaInset ?? {};
  const c = tg.contentSafeAreaInset ?? {};
  root.style.setProperty('--app-top', `${(a.top ?? 0) + (c.top ?? 0)}px`);
  root.style.setProperty('--app-bottom', `${(a.bottom ?? 0) + (c.bottom ?? 0)}px`);
  root.style.setProperty('--app-left', `${(a.left ?? 0) + (c.left ?? 0)}px`);
  root.style.setProperty('--app-right', `${(a.right ?? 0) + (c.right ?? 0)}px`);
}
```

## Viewport

- `tg.viewportHeight` updates live but its refresh rate is too low to smoothly follow the bottom edge. Do not use it to pin bottom UI.
- `tg.viewportStableHeight` changes only after gestures and animations settle. Use it, or `--tg-viewport-stable-height`, for bottom-pinned elements.
- `viewportChanged` payload: `{ isStateStable: boolean }`. `true` means resizing finished; `false` means it is ongoing.

```css
html, body {
  margin: 0;
  min-height: var(--tg-viewport-stable-height, 100vh);
}
```

The docs do not document keyboard-driven viewport behavior on iOS or Android, `100vh` pitfalls, or a fixed-layout recipe. Test with the keyboard open and prefer `dvh`/stable height plus visual inspection over assumptions.

## Closing confirmation and swipes

```js
if (tg.isVersionAtLeast('6.2')) {
  tg.enableClosingConfirmation(); // ask before closing if work would be lost
}
```

- `enableClosingConfirmation()`, `disableClosingConfirmation()`, `isClosingConfirmationEnabled`; Bot API 6.2+.
- Vertical swipes (Bot API 7.7+): `enableVerticalSwipes()`, `disableVerticalSwipes()`, `isVerticalSwipesEnabled`.
- Even with swipes disabled, the user can still minimize/close by swiping the header.

## Native dialogs

Bot API 6.2+ provides `showPopup(params[, callback])`, `showAlert(message[, callback])`, and `showConfirm(message[, callback])`. The docs do not specify browser `alert`/`confirm`/`prompt` behavior inside Telegram; prefer the native methods.

## CSS starting point

```css
:root {
  --app-bg: var(--tg-theme-bg-color, #ffffff);
  --app-text: var(--tg-theme-text-color, #111111);
  --app-hint: var(--tg-theme-hint-color, #707579);
  --app-link: var(--tg-theme-link-color, #2481cc);
  --app-secondary-bg: var(--tg-theme-secondary-bg-color, #f1f1f1);
  --app-button: var(--tg-theme-button-color, #2481cc);
  --app-button-text: var(--tg-theme-button-text-color, #ffffff);
  --app-destructive: var(--tg-theme-destructive-text-color, #d92c2c);
  --app-top: calc(
    var(--tg-safe-area-inset-top, env(safe-area-inset-top, 0px)) +
    var(--tg-content-safe-area-inset-top, 0px)
  );
  --app-bottom: calc(
    var(--tg-safe-area-inset-bottom, env(safe-area-inset-bottom, 0px)) +
    var(--tg-content-safe-area-inset-bottom, 0px)
  );
  --app-left: var(--tg-safe-area-inset-left, env(safe-area-inset-left, 0px));
  --app-right: var(--tg-safe-area-inset-right, env(safe-area-inset-right, 0px));
}

* { box-sizing: border-box; }

html, body {
  margin: 0;
  min-height: var(--tg-viewport-stable-height, 100vh);
  background: var(--app-bg);
  color: var(--app-text);
  font: 16px/1.4 system-ui, -apple-system, sans-serif;
}

.app {
  min-height: inherit;
  padding:
    calc(var(--app-top) + 16px)
    calc(var(--app-right) + 16px)
    calc(var(--app-bottom) + 16px)
    calc(var(--app-left) + 16px);
}
```

## Common UI mistakes

| Mistake | Fix |
|---|---|
| `requestFullscreen().catch(...)` | No return value is documented; chaining `.catch()` throws. Use `fullscreenFailed` |
| Using `viewportHeight` for a bottom bar | Use `viewportStableHeight` |
| Hardcoding light colors | Use `--tg-theme-*` with fallbacks |
| Ignoring `themeChanged` | Re-read theme values or rely on CSS variables |
| Using `BackButton` as browser history | Implement your own navigation |
| Assuming `setHeaderColor` accepts any color before 6.9 | Gate arbitrary colors; use theme keywords |
| Forgetting `ready()` | The loading placeholder stays until full page load |
| Hiding the button but keeping a stale click handler | Remove handlers with `offClick` / `offEvent` |
| Ignoring safe areas in fullscreen | Combine both inset sources |
| Using `MainButton.setParams({ isVisible: true })` | Use snake_case `is_visible` |
