---
name: telegram-mini-apps
description: Use when building, reviewing, or debugging Telegram Mini Apps (Web Apps), including telegram-web-app.js initialization, initData validation, launch paths, BottomButton/theme/fullscreen/safe-area UI, CloudStorage/DeviceStorage/biometrics, QR/location/sensors, Telegram Stars payments, and Bot API version compatibility.
---

# Telegram Mini Apps (Web Apps)

## Overview

A Mini App is an HTTPS web frontend opened inside Telegram plus a bot backend. Two rules drive every correct implementation:

1. The **launch path** determines which data and actions exist.
2. Trust only **server-validated `initData`**, and gate newer APIs with `Telegram.WebApp.isVersionAtLeast(...)`.

The official docs use "Mini App" and "Web App" interchangeably. This skill reflects the Web Apps page reviewed on 2026-10-29, whose changelog ends at Bot API 10.1.

## When to use

- Building or extending a Mini App with React, Vue, Svelte, or vanilla JS.
- Adding authentication, Telegram Stars payments, storage, biometrics, QR, location, sensors, sharing, or fullscreen.
- Debugging initData validation, launch-mode behavior, version crashes, theme, safe-area, or viewport bugs.

Not for pure Bot API features without a web UI, or the separate Telegram Login Widget.

## Build workflow

1. **Choose launch paths.** Ask where the app opens. The path changes auth, messaging, and available features.
2. **Design the backend.** Frontend is static/HTTPS; the bot token stays server-side. The backend validates `initData`, issues your own session, and receives bot updates via webhook.
3. **Bootstrap the client.** Load `telegram-web-app.js` in `<head>` before app scripts, then call `ready()` and `expand()`.
4. **Authenticate.** Send raw `Telegram.WebApp.initData` to the server. Validate it before parsing or trusting any field. Use `user.id` as the stable subject, never `username`.
5. **Build the UI.** Use Telegram theme CSS variables, `MainButton`/`SecondaryButton`, `BackButton`, safe areas, and `viewportStableHeight`. Call `enableClosingConfirmation()` when leaving would lose work.
6. **Add features.** Use the reference files for exact signatures, limits, events, and version gates.
7. **Test on real clients.** Test server plus iOS, Android, Desktop, and macOS where possible; check light/dark, compact/fullscreen, and keyboard states.

### Launch path matrix

| Launch path | Bot API construct | `initData` | `query_id` | `sendData` | Chat access |
|---|---|---|---|---|---|
| Keyboard button | `KeyboardButton.web_app` | empty | no | yes, max 4096 bytes, closes app | Bot receives `web_app_data` service message |
| Inline button | `InlineKeyboardButton.web_app` | user data | yes | no | `answerWebAppQuery` |
| Menu button | `MenuButtonWebApp` via `setChatMenuButton` | same as inline button | yes | no | `answerWebAppQuery` |
| Main Mini App / direct link | BotFather + `t.me` links | user data plus chat context for direct links | usually no | no | none |
| Inline mode | `InlineQueryResultsButton.web_app` | empty | no | no | none; use `switchInlineQuery` |
| Attachment menu | BotFather `/setattach` | user plus `receiver`/`chat` | yes | no | `answerWebAppQuery` |
| Chat join request | `sendChatJoinRequestWebApp` | user plus chat and `chat_join_request_query_id` | no | no | `answerChatJoinRequestQuery` |

Keyboard-button and inline-mode launches have an empty `initData`, so do not attempt normal user authentication there.

### Minimum Bot API versions

| Version | Key additions |
|---|---|
| 6.0 | `WebApp` object, `answerWebAppQuery`, menu-button launch |
| 6.1 | `version`, `isVersionAtLeast`, `BackButton`, haptics, header/background colors, `openInvoice` |
| 6.2 | closing confirmation, `showPopup`/`showAlert`/`showConfirm`, `is_premium` |
| 6.4 | `platform`, QR scanner, clipboard, `openLink` options |
| 6.7 | inline-mode and direct-link launches, `switchInlineQuery` |
| 6.9 | `CloudStorage`, `requestContact`, `requestWriteAccess`, arbitrary header color |
| 7.0 | `SettingsButton`, expanded theme colors, `openTelegramLink` no longer closes the app |
| 7.2 | `BiometricManager` |
| 7.7 | vertical swipe controls, `scanQrPopupClosed` |
| 7.8 | Main Mini App, `shareToStory` |
| 7.10 | `BottomButton` rename, `SecondaryButton`, bottom bar color |
| 8.0 | fullscreen, safe areas, orientation lock, home screen, emoji status, sharing/downloads, location, sensors |
| 9.0 | `DeviceStorage`, `SecureStorage` |
| 9.1 | `hideKeyboard` |
| 9.5 | `iconCustomEmojiId` on `BottomButton` |
| 9.6 | `requestChat` |
| 10.1 | `chat_join_request_query_id` |

## Authentication rules

- Send `Telegram.WebApp.initData` to the server; never authorize from `initDataUnsafe`.
- HMAC check: build the data-check string from **all received fields except `hash`**. Do **not** remove `signature` when computing the HMAC; current clients include it.
- Ed25519 check (third parties): remove **both `hash` and `signature`**, prepend `<bot_id>:WebAppData\n`, then verify with Telegram's published key.
- Check `auth_date`; the docs recommend it but do not prescribe a TTL. A short configurable window (for example 5-10 minutes) is an implementation choice.
- Do not require `query_id` for authentication. It is optional and only needed for `answerWebAppQuery`.
- Optional replay protection should key on the validated `hash`, not on `query_id`.
- `sendData` payloads arrive as an unsigned `web_app_data` service message; validate their contents on the server.

Full algorithms and code: `references/security.md`.

## UI rules

- Put `telegram-web-app.js` in `<head>` before any other script.
- Call `ready()` as early as possible; call `expand()` unless fullscreen is requested.
- Use `--tg-theme-*` CSS variables with fallbacks and react to `themeChanged`.
- `MainButton` and `SecondaryButton` are `BottomButton` instances. `setParams()` uses snake_case fields such as `is_visible` and `text_color`.
- `BackButton` does not navigate automatically; call `show()`/`hide()` and handle `backButtonClicked` yourself.
- Pin bottom UI with `viewportStableHeight`, not `viewportHeight`.
- Respect both `--tg-safe-area-inset-*` and `--tg-content-safe-area-inset-*`; combine them with `env(safe-area-inset-*)`.
- No return value is documented for `requestFullscreen()`; do not chain `.catch()`. Handle `fullscreenChanged` and `fullscreenFailed`.
- Call `setHeaderColor()` even in fullscreen: the header is transparent there, and the color determines status-bar contrast.

Details: `references/ui.md`.

## Common mistakes

| Mistake | Fix |
|---|---|
| Removing `signature` from the HMAC data-check string | Remove only `hash` for HMAC; remove both only for Ed25519 |
| Requiring `query_id` to log in | Treat it as optional; use `user.id` after validation |
| Trusting `initDataUnsafe` for server authorization | Send raw `initData` and validate hash/signature server-side |
| Calling `requestFullscreen().catch(...)` | No return value is documented; chaining `.catch()` throws. Listen for `fullscreenFailed` |
| Using `viewportHeight` for bottom bars | Use `viewportStableHeight` or `--tg-viewport-stable-height` |
| Calling `sendData()` from any launch path | It works only for keyboard-button Mini Apps |
| Using `initData` from keyboard-button or inline-mode launches | It is empty by design; use the bot context or `sendData` |
| Granting a purchase from the Mini App `paid` status | Grant only after the bot receives `successful_payment` |
| Charging digital goods in fiat | Digital goods inside Telegram require Telegram Stars (`XTR`) |
| Using `openScanQrPopup` | The documented methods are `showScanQrPopup` and `closeScanQrPopup` |
| Assuming BackButton uses browser history | It is a manual UI control with a click event |

## Verification checklist

- [ ] Production URL is HTTPS; the bot token never reaches the client.
- [ ] `telegram-web-app.js` loads before app code; `ready()` and `expand()` are called.
- [ ] `initData` is validated server-side; `signature` is not excluded from HMAC; `auth_date` is checked.
- [ ] No `query_id` requirement; empty-initData launch modes are handled.
- [ ] Every API newer than the minimum supported version is gated or has a fallback.
- [ ] Theme variables, dark mode, safe areas, and stable viewport are handled.
- [ ] Buttons use correct `BottomButton` API; closing confirmation is enabled where needed.
- [ ] Payment entitlements are granted only from `successful_payment`, idempotently.
- [ ] Tested on iOS, Android, Desktop/macOS, light/dark, compact/fullscreen, and with the keyboard open.
- [ ] Storage limits and biometric/location/QR/sensor failure paths are handled.

## References

- `references/launch-and-init.md` - launch paths, initData fields, core WebApp object, events.
- `references/security.md` - HMAC/Ed25519 validation, auth_date, replay, session pattern, code.
- `references/ui.md` - theme, buttons, fullscreen, safe areas, viewport, dialogs.
- `references/payments.md` - Telegram Stars, invoices, pre-checkout, subscriptions, refunds.
- `references/storage-and-devices.md` - Cloud/Device/Secure storage, biometrics, location, QR, sensors, haptics.
- `references/social-and-engagement.md` - sharing, downloads, contacts, home screen, emoji status, chat requests.
- `references/testing-and-version-matrix.md` - test server, debug modes, platforms, full version matrix.
