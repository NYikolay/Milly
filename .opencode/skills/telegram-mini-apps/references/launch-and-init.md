# Launch Paths, Initialization, and initData

Source: https://core.telegram.org/bots/webapps (reviewed 2026-10-29; latest Web Apps changelog entry: Bot API 10.1, 2026-06-11). Bot API types: https://core.telegram.org/bots/api.

## Initialization

Place the official script in `<head>` before any other scripts:

```html
<script src="https://telegram.org/js/telegram-web-app.js"></script>
```

The docs show the URL as a placeholder (`{telegram_web_app_script_url}`); the literal public URL above is the standard endpoint.

After it loads, `window.Telegram.WebApp` exists. Call `ready()` as soon as the essential UI is rendered, and `expand()` unless requesting fullscreen:

```js
const tg = window.Telegram.WebApp;
tg.ready();
tg.expand();

if (tg.isVersionAtLeast('6.2')) {
  tg.enableClosingConfirmation();
}
```

If `ready()` is not called, Telegram hides the loading placeholder only when the page has fully loaded.

## Core WebApp object

| Property / method | Type | Notes | Minimum version |
|---|---|---|---|
| `initData` | String | Raw query string. Validate server-side before use. | 6.0 |
| `initDataUnsafe` | WebAppInitData | Parsed object. Must not be trusted for authorization. | 6.0 |
| `version` | String | Bot API version supported by the user's Telegram app. | 6.1 |
| `platform` | String | Platform name. The docs do not enumerate values. | 6.4 |
| `colorScheme` | String | `"light"` or `"dark"`. Also `var(--tg-color-scheme)`. | 6.0 |
| `themeParams` | ThemeParams | Current theme colors. | 6.0 |
| `isExpanded` | Boolean | Whether the app is at maximum available height. | 6.0 |
| `isActive` | Boolean | Whether the app is active (not minimized). | 8.0 |
| `isFullscreen` | Boolean | Whether fullscreen mode is active. | 8.0 |
| `viewportHeight` | Float | Live visible height. Do not use to pin bottom UI. | 6.0 |
| `viewportStableHeight` | Float | Last stable visible height. Use for bottom-pinned UI. | 6.0 |
| `headerColor` / `backgroundColor` / `bottomBarColor` | String | Current colors in `#RRGGBB`. Bottom bar is 7.10+. | 6.1 / 6.1 / 7.10 |
| `isClosingConfirmationEnabled` | Boolean | Current confirmation state. | 6.2 |
| `isVerticalSwipesEnabled` | Boolean | Current swipe state. | 7.7 |
| `isOrientationLocked` | Boolean | Current orientation lock state. | 8.0 |
| `safeAreaInset` / `contentSafeAreaInset` | Object | `{top, bottom, left, right}` in pixels. | 8.0 |
| `ready()` | Function | Hides the loading placeholder. Call early. | 6.0 |
| `expand()` | Function | Expands to maximum height. | 6.0 |
| `close()` | Function | Closes the Mini App. | 6.0 |
| `sendData(data)` | Function | Sends data to the bot as a service message; max 4096 bytes; closes the app. Keyboard-button launches only. | 6.0 |
| `isVersionAtLeast(version)` | Function | Returns `true` if the client supports the passed Bot API version or newer. | 6.1 |
| `setHeaderColor(color)` | Function | `#RRGGBB` or keywords `bg_color`, `secondary_bg_color`. Arbitrary colors require 6.9+. | 6.1 |
| `setBackgroundColor(color)` | Function | `#RRGGBB` or `bg_color`, `secondary_bg_color`. | 6.1 |
| `setBottomBarColor(color)` | Function | `#RRGGBB` or `bg_color`, `secondary_bg_color`, `bottom_bar_bg_color`; also colors the Android navigation bar. | 7.10 |
| `enableClosingConfirmation()` / `disableClosingConfirmation()` | Function | Toggle the close confirmation dialog. | 6.2 |
| `enableVerticalSwipes()` / `disableVerticalSwipes()` | Function | Toggle swipe-to-close/minimize. Header swipes always remain available. | 7.7 |
| `openLink(url[, options])` | Function | Opens an external browser. Requires a user gesture. `options.try_instant_view=true` since 6.4. | 6.1 |
| `openTelegramLink(url)` | Function | Opens a Telegram link inside Telegram. Before 7.0 it closed the Mini App; it no longer does. | 6.1 |
| `switchInlineQuery(query[, choose_chat_types])` | Function | Inserts the bot username and inline query into the current chat input. Chat types: `users`, `bots`, `groups`, `channels`. | 6.7 |
| `openInvoice(url[, callback])` | Function | Opens an invoice; callback receives the status. See `payments.md`. | 6.1 |
| `onEvent(eventType, handler)` / `offEvent(eventType, handler)` | Function | Event subscription. Inside a handler, `this` is `Telegram.WebApp`. | 6.0 |
| `showPopup(params[, callback])` | Function | Native popup with buttons. | 6.2 |
| `showAlert(message[, callback])` | Function | Native alert. | 6.2 |
| `showConfirm(message[, callback])` | Function | Native confirm. | 6.2 |
| `readTextFromClipboard([callback])` | Function | Reads clipboard text; requires user interaction. | 6.4 |
| `hideKeyboard()` | Function | Hides the on-screen keyboard if visible. | 9.1 |
| `requestFullscreen()` / `exitFullscreen()` | Function | Fullscreen controls. No promise/callback is documented. | 8.0 |
| `lockOrientation()` / `unlockOrientation()` | Function | Lock to the current portrait or landscape mode. | 8.0 |

`postEvent` is not documented on the current Web Apps page; do not rely on it.

## Launch paths

### Keyboard button

Bot API: `KeyboardButton.web_app` of type `WebAppInfo`. Private chats only.

- `initData` is empty.
- `sendData(data)` is available and is the only return channel. Data arrives as a `web_app_data` service message (`WebAppData`), maximum 4096 bytes; the app closes after sending.
- The bot should treat `data` and `button_text` as untrusted: a bad client can send arbitrary values.

### Inline button

Bot API: `InlineKeyboardButton.web_app` of type `WebAppInfo`. Private chats only; not for business-account messages.

- `initData` includes user data and `query_id`.
- The bot can call `answerWebAppQuery(web_app_query_id, result)` to send an `InlineQueryResult` message on behalf of the user and close the app.
- `result` is one of the Bot API `InlineQueryResult` types.

### Menu button

Bot API: `MenuButtonWebApp` (`type: "web_app"`, `text`, `web_app`) set via `setChatMenuButton` or BotFather `/setmenubutton`.

- Launches are otherwise identical to inline-button launches, including `query_id`.
- Available since Bot API 6.0.

### Main Mini App and direct links

- Main Mini App: configured in BotFather; profile button and `https://t.me/botusername?startapp[=value]`.
- Direct link: `https://t.me/botusername/appname?startapp=value[&mode=compact]`.
- `startapp` is passed as `start_param` in init data and as the GET parameter `tgWebAppStartParam`.
- Direct links include `chat_type` and `chat_instance`; both launch types have no chat read/write access.
- Since Bot API 7.6, direct-link apps default to full-screen height; `mode=compact` opens half-height.
- Main Mini App support was added in Bot API 7.8; direct-link launch support in 6.7.

### Inline mode

Bot API: `InlineQueryResultsButton.web_app` in `answerInlineQuery`.

- `initData` is empty.
- No chat access: the app cannot read messages or send on the user's behalf.
- To return the user to inline mode, call `switchInlineQuery(query[, choose_chat_types])`.
- Added in Bot API 6.7.

### Attachment menu

Bot API: BotFather `/setattach` or Bot Settings > Configure Attachment Menu; links use `?startattach`.

- `startattach` is passed as `start_param` and `tgWebAppStartParam`.
- Init data can include `receiver` (private-chat partner) and `chat` (group/channel), plus `query_id`.
- `answerWebAppQuery` sends a message on the user's behalf to the originating chat and closes the app.
- Attachment-menu integration is limited to major advertisers on the Telegram Ad Platform; all bots can use it on the test server.
- The main button is hidden until the user interacts with the attachment-menu Mini App.

### Chat join request

Bot API: `sendChatJoinRequestWebApp(chat_join_request_query_id, web_app_url)`; finish with `answerChatJoinRequestQuery`.

- The bot receives `chat_join_request` with a `query_id`.
- Init data includes user data, chat data, and `chat_join_request_query_id` (added in Bot API 10.1).
- `chat_join_request_query_id` is not `query_id`; use the matching Bot API method to finish the join request.

## WebAppInitData fields

`initData` is empty for keyboard-button and inline-mode launches.

| Field | Type | Meaning |
|---|---|---|
| `query_id` | String, optional | Mini App session identifier required for `answerWebAppQuery`. |
| `chat_join_request_query_id` | String, optional | Identifier for `answerChatJoinRequestQuery` (Bot API 10.1+). |
| `user` | WebAppUser, optional | Current user. |
| `receiver` | WebAppUser, optional | Chat partner for attachment-menu launches in private chats. |
| `chat` | WebAppChat, optional | Chat for attachment-menu launches or join-request flows. |
| `chat_type` | String, optional | `sender`, `private`, `group`, `supergroup`, or `channel`; direct-link launches only. |
| `chat_instance` | String, optional | Global chat identifier; direct-link launches only. |
| `start_param` | String, optional | Deep-link value from `startapp`/`startattach`. The field description mentions `startattach`; launch sections also pass `startapp`. |
| `can_send_after` | Integer, optional | Seconds after which a message can be sent via `answerWebAppQuery`. |
| `auth_date` | Integer | Unix time when the form was opened. |
| `hash` | String | HMAC-SHA-256 over all passed fields, for bot validation. |
| `signature` | String | Ed25519 signature of all fields except `hash` and `signature`, for third-party validation. |

### WebAppUser

| Field | Type | Notes |
|---|---|---|
| `id` | Integer | Stable user ID; at most 52 significant bits. |
| `is_bot` | Boolean, optional | Returned in `receiver` only. |
| `first_name` | String | Required. |
| `last_name` | String, optional | |
| `username` | String, optional | Mutable; do not use as an authorization key. |
| `language_code` | String, optional | In `user` only. |
| `is_premium` | Boolean, optional | Since Bot API 6.2. |
| `added_to_attachment_menu` | Boolean, optional | Since 6.9. |
| `allows_write_to_pm` | Boolean, optional | Since 6.9; set by `requestWriteAccess`. |
| `photo_url` | String, optional | Available to all Mini Apps since Bot API 8.0, subject to privacy settings. |

### WebAppChat

| Field | Type | Notes |
|---|---|---|
| `id` | Integer | Chat ID. |
| `type` | String | `group`, `supergroup`, or `channel`. |
| `title` | String | Chat title. |
| `username` | String, optional | |
| `photo_url` | String, optional | Attachment-menu launches only. |

## Core and UI events

Subscribe with `tg.onEvent(name, handler)`; remove with `tg.offEvent(name, handler)`.

| Event | Minimum version | Payload |
|---|---|---|
| `themeChanged` | 6.0 | none; read `this.themeParams`, `this.colorScheme` |
| `viewportChanged` | 6.0 | `{ isStateStable: boolean }` |
| `activated` / `deactivated` | 8.0 | none |
| `safeAreaChanged` / `contentSafeAreaChanged` | 8.0 | none; read `this.safeAreaInset` / `this.contentSafeAreaInset` |
| `fullscreenChanged` | 8.0 | none; read `this.isFullscreen` |
| `fullscreenFailed` | 8.0 | `{ error: "UNSUPPORTED" \| "ALREADY_FULLSCREEN" }` |
| `mainButtonClicked` | 6.0 | none |
| `secondaryButtonClicked` | 7.10 | none |
| `backButtonClicked` | 6.1 | none |
| `settingsButtonClicked` | 6.1 | none |
| `popupClosed` | 6.2 | `{ button_id: string \| null }` |
| `invoiceClosed` | 6.1 | `{ url, status }`; see `payments.md` |

Feature-specific events are documented in the corresponding reference files.

## Deep links and legacy parameters

- Only `tgWebAppStartParam` is documented on the current page as a GET parameter.
- Older `tgWebAppData`, `tgWebAppVersion`, `tgWebAppPlatform`, and `tgWebAppThemeParams` URL/hash parameters are absent from the current docs. Use `Telegram.WebApp.initData`, `.version`, `.platform`, and `.themeParams` instead.
- Link forms:
  - `https://t.me/botusername?startapp=value`
  - `https://t.me/botusername/appname?startapp=value&mode=compact`
  - `https://t.me/botusername?startattach=value`
  - `https://t.me/botusername?startattach&choose=users+bots`

## Version notes

- Version gating is expressed in **Bot API versions**, not a separate Web App version.
- `WebApp.platform` values are not enumerated in the docs; branch on capabilities, not assumed platform names, where possible.
- `openLink` requires a user gesture.
- `sendData` is keyboard-button only; do not use it as a general backend API.
