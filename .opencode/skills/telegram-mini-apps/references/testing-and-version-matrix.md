# Testing, Platforms, and Version Matrix

Source: https://core.telegram.org/bots/webapps (reviewed 2026-10-29). Additional Bot API changelog references are noted where they go beyond the Web Apps page.

## Test environment

The test environment is completely separate from production. Create a **new user account** and a **new bot** with @BotFather.

Login instructions:

- **iOS:** tap the Settings icon 10 times > Accounts > Login to another account > Test.
- **Telegram Desktop:** open Settings > hold Shift + Alt and right-click "Add Account" > select "Test Server".
- **macOS:** click the Settings icon 10 times to open the Debug Menu, then Cmd + click "Add Account" and log in by phone number.

Test Bot API requests use:

```text
https://api.telegram.org/bot<token>/test/METHOD_NAME
```

In the test environment you may use HTTP links without TLS. Production Mini App URLs must be HTTPS.

## Debug mode

### iOS

1. In Telegram, tap Settings 10 times and enable "Allow Web View Inspection".
2. Connect the phone to a Mac with a USB cable.
3. In Safari: Develop > [device name].
4. Launch the Mini App; it appears in the Develop menu.

### Android

1. Enable USB debugging on the device.
2. In Telegram Settings, scroll to the bottom and press/hold the version number twice.
3. Choose "Enable WebView Debug".
4. Open `chrome://inspect/#devices` in Chrome and launch the Mini App.

### Telegram Desktop (Windows/Linux)

1. Use the Beta build (not supported on Telegram Desktop for macOS yet).
2. Settings > Advanced > Experimental settings > Enable webview inspection.
3. Right-click in the WebView and choose Inspect.

### Telegram macOS

1. Use the Beta build.
2. Click the Settings icon 5 times quickly to open the debug menu and enable "Debug Mini Apps".
3. Right-click in the Mini App and choose Inspect Element.

## Platform notes

- The docs do not publish a supported-platform list or a per-platform feature matrix. Branch on capability and failure events, not on assumed platform support.
- Android exposes hardware/performance data in the User-Agent:

```text
Telegram-Android/{app_version} ({manufacturer} {model}; Android {android_version}; SDK {sdk_version}; {performance_class})
```

`performance_class` is `LOW`, `AVERAGE`, or `HIGH`. Use it to reduce animations/effects on low-performance devices.

- `setBottomBarColor()` also colors the Android navigation bar.
- `downloadFile()` is most reliable when the server sends `Content-Disposition` and `Access-Control-Allow-Origin: https://web.telegram.org`.
- The docs do not document `web.telegram.org` as a test target beyond the CORS note, and do not document iOS/Android keyboard-driven viewport behavior or `100vh` pitfalls. Test these directly.
- The docs do not document caching behavior for `telegram-web-app.js`. Use normal cache/versioning practices and verify on target clients.

## Version matrix

Dates and versions are as documented on the Web Apps page unless marked "Bot API changelog".

| Date | Version | Web Apps additions/changes |
|---|---|---|
| 2022-04-16 | 6.0 | WebApp object, `answerWebAppQuery`, `SentWebAppMessage`, menu-button launch |
| 2022-06-20 | 6.1 | `version`, `headerColor`, `backgroundColor`, `BackButton`, `HapticFeedback`, `isVersionAtLeast`, `setHeaderColor`, `setBackgroundColor`, `openLink`, `openTelegramLink`, `openInvoice`, `secondary_bg_color`, `offClick`, `chat`, `can_send_after`, `backButtonClicked`, `settingsButtonClicked`, `invoiceClosed`; `createInvoiceLink` (Bot API) |
| 2022-08-12 | 6.2 | `isClosingConfirmationEnabled`, `enableClosingConfirmation`, `disableClosingConfirmation`, `showPopup`, `showAlert`, `showConfirm`, `is_premium`, `popupClosed` |
| 2022-12-30 | 6.4 | `platform`, `openLink` options, `showScanQrPopup`, `closeScanQrPopup`, `readTextFromClipboard`, `qrTextReceived`, `clipboardTextReceived` |
| 2023-04-21 | 6.7 | Inline-mode and direct-link launches, `switchInlineQuery` |
| 2023-09-22 | 6.9 | `CloudStorage`, `requestWriteAccess`, `requestContact`, `added_to_attachment_menu`, `allows_write_to_pm`, `writeAccessRequested`, `contactRequested`, arbitrary header colors |
| 2023-12-29 | 7.0 | `SettingsButton`, theme fields (`header_bg_color`, `accent_text_color`, section colors, `subtitle_text_color`, `destructive_text_color`), `openTelegramLink` no longer closes the app |
| 2024-03-31 | 7.2 | `BiometricManager`, biometric events |
| 2024-05-28 | 7.4 | Telegram Stars currency `XTR` (Bot API changelog) |
| 2024-07-01 | 7.6 | `section_separator_color`; direct-link default opening mode changed to full height |
| 2024-07-07 | 7.7 | `isVerticalSwipesEnabled`, `enableVerticalSwipes`, `disableVerticalSwipes`, `scanQrPopupClosed` |
| 2024-07-31 | 7.8 | Main Mini App setup, `shareToStory` |
| 2024-09-06 | 7.10 | `SecondaryButton`, `BottomButton` rename, `bottomBarColor`, `setBottomBarColor`, `bottom_bar_bg_color`, `secondaryButtonClicked` |
| 2024-11-17 | 8.0 | Fullscreen, safe areas, orientation lock, home-screen shortcuts, emoji status, `shareMessage`, `downloadFile`, `LocationManager`, motion sensors, Stars subscriptions/gifts, loading-screen customization, Android hardware info, `photo_url`, third-party initData validation, iOS debugging |
| 2025-04-11 | 9.0 | `DeviceStorage`, `SecureStorage`; subscription maximum raised to 10,000 Stars (Bot API changelog) |
| 2025-07-03 | 9.1 | `hideKeyboard` |
| 2026-03-01 | 9.5 | `iconCustomEmojiId` on `BottomButton` |
| 2026-04-03 | 9.6 | `requestChat` |
| 2026-06-11 | 10.1 | `chat_join_request_query_id`, chat join request Mini Apps |
| 2026-07-14 | 10.2 | Subscription-change notifications, `BotSubscriptionUpdated` (Bot API changelog; not on the reviewed Web Apps page) |

The Web Apps page reviewed on 2026-10-29 ends at Bot API 10.1. The Bot API changelog may be ahead of it; check both when using brand-new features.

## Release checklist

- [ ] Production URL is HTTPS; test URL may use HTTP only in the test environment.
- [ ] `telegram-web-app.js` loads first in `<head>`.
- [ ] `ready()` and `expand()` are called; fullscreen path is gated.
- [ ] initData validation is server-side and correct; no secrets in the client.
- [ ] Every API above the supported baseline is gated by `isVersionAtLeast`.
- [ ] Theme colors use CSS variables with fallbacks; dark mode checked.
- [ ] Safe areas and stable viewport are respected on notched devices.
- [ ] Buttons use `BottomButton`; `BackButton` navigation is implemented.
- [ ] Closing confirmation is enabled where data loss is possible.
- [ ] Payments grant only after `successful_payment`; fulfillment is idempotent.
- [ ] Storage limits and error-first callbacks are handled.
- [ ] Biometric/location/QR/sensor failure paths are handled, including `UNSUPPORTED`.
- [ ] Tested on iOS, Android, Desktop/macOS, light/dark, compact/fullscreen, keyboard open, slow network.
- [ ] Android low-performance devices checked; animations reduced if needed.
- [ ] Inline button/menu/attachment flows use `query_id` and `answerWebAppQuery` correctly.
- [ ] Keyboard-button flow uses `sendData` and treats `web_app_data` as untrusted.
- [ ] Inline-mode/direct-link flows do not assume chat access.

## Documented gaps to treat as implementation decisions

The docs do not specify:

- A supported platform/client list or per-platform feature matrix.
- Keyboard-driven viewport behavior on iOS/Android; `100vh` pitfalls; fixed-layout recipes.
- Caching or versioning behavior for `telegram-web-app.js`.
- `web.telegram.org` test guidance beyond the download CORS note.
- An `auth_date` TTL, clock-skew tolerance, or replay-attack guidance.
- A key-retrieval endpoint or rotation policy for the Ed25519 public keys.
- A `postEvent` API, `QRScanner` object, `openLocationSettings`, `openHelpGuide`, `isDeviceStorageSupported`, or `biometricAuthCompleted` event.
- A private-chat-only restriction for biometrics.
- A `shareToStory` completion callback/event.
- A download completion status beyond `downloading`/`cancelled`.
- `requestContact` response fields such as `contact`, `auth_date`, or `hash`.

Make these choices explicitly, document them, and test them on target clients.
