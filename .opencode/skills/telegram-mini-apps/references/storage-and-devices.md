# Storage, Biometrics, Location, QR, Sensors, Haptics

Source: https://core.telegram.org/bots/webapps (reviewed 2026-10-29).

## Storage selection

| Need | Use | Limits |
|---|---|---|
| Small synced state across devices | `CloudStorage` | 1024 keys per user per bot; key 1-128 chars; value 0-4096 chars |
| Larger local cache on one device | `DeviceStorage` | 5 MB per user per bot |
| Tokens, secrets, sensitive auth state | `SecureStorage` | 10 items per user per bot; encrypted at rest |

`DeviceStorage` and `SecureStorage` are Bot API 9.0+. `CloudStorage` is 6.9+. None of them is a replacement for server-side storage of critical business state.

## CloudStorage

Each bot can store up to 1024 items per user. Keys must be 1-128 characters using only `A-Z`, `a-z`, `0-9`, `_`, and `-`. Values are 0-4096 characters.

| Method | Callback |
|---|---|
| `setItem(key, value[, callback])` | `(error, stored: boolean)` |
| `getItem(key, callback)` | `(error, value)` |
| `getItems(keys, callback)` | `(error, values)` |
| `removeItem(key[, callback])` | `(error, removed: boolean)` |
| `removeItems(keys[, callback])` | `(error, removed: boolean)` |
| `getKeys(callback)` | `(error, keys)` |

```js
tg.CloudStorage.setItem('theme', 'dark', (error, stored) => {
  if (error) console.error(error);
});
```

- Callbacks are error-first: on error the first argument contains the error; on success it is `null`.
- All methods return the object for chaining.
- There is no `clear()` and no documented CloudStorage event.
- The docs do not name error codes such as `STORAGE_FULL`; handle the error object defensively.

## DeviceStorage

Persistent local storage on the user's device, scoped to the bot. Conceptually similar to `localStorage`.

| Method | Callback |
|---|---|
| `setItem(key, value[, callback])` | `(error, stored: boolean)` |
| `getItem(key, callback)` | `(error, value)` |
| `removeItem(key[, callback])` | `(error, removed: boolean)` |
| `clear([callback])` | `(error, cleared: boolean)` |

- Limit: 5 MB per user per bot.
- The docs do not document a support-detection property, key/value length limits, or restoration behavior.
- No `getItems`, `removeItems`, or `getKeys`.

## SecureStorage

Encrypted at rest: iOS Keychain, Android Keystore. Suitable for tokens, secrets, and authentication state.

| Method | Callback |
|---|---|
| `setItem(key, value[, callback])` | `(error, stored: boolean)` |
| `getItem(key, callback)` | `(error, value, restorable: boolean)` |
| `restoreItem(key[, callback])` | `(error, value)` |
| `removeItem(key[, callback])` | `(error, removed: boolean)` |
| `clear([callback])` | `(error, cleared: boolean)` |

- Limit: 10 items per user per bot.
- If `getItem` does not find a key, the second argument is `null` and the third argument says whether the key can be restored from the current device.
- `restoreItem` asks the user for permission to restore a value.
- The docs do not document key/value length limits or a support-detection property, and do not describe desktop/web behavior.
- Store a per-device token or session secret here, not the bot token.

## BiometricManager

Bot API 7.2+. Initialize before first use.

```js
const bm = tg.BiometricManager;

bm.init(() => {
  if (!bm.isBiometricAvailable) return;

  bm.requestAccess({ reason: 'Confirm payments' }, (granted) => {
    if (!granted) return;

    bm.authenticate({ reason: 'Confirm payment' }, (ok, token) => {
      if (!ok) return;
      // Send token to your backend for verification/binding.
    });
  });
});
```

Properties:

| Property | Meaning |
|---|---|
| `isInited` | Object initialized |
| `isBiometricAvailable` | Biometrics available on this device |
| `biometricType` | `finger`, `face`, or `unknown` |
| `isAccessRequested` | Permission requested |
| `isAccessGranted` | Permission granted |
| `isBiometricTokenSaved` | Token saved in secure storage |
| `deviceId` | Device identifier for matching the token |

Methods: `init([callback])`, `requestAccess(params[, callback])`, `authenticate(params[, callback])`, `updateBiometricToken(token, [callback])`, `openSettings()`.

- `requestAccess` and `authenticate` accept an optional `reason` of 0-128 characters.
- `authenticate` callback: `(success, biometricToken)`.
- `updateBiometricToken('')` removes the saved token.
- `openSettings()` requires user interaction.
- Events: `biometricManagerUpdated` (none), `biometricAuthRequested` (`{ isAuthenticated, biometricToken? }`), `biometricTokenUpdated` (`{ isUpdated }`).
- The docs do not document `biometricAuthCompleted`, a private-chat-only restriction, platform support, or token security guidance. Do not claim those as documented facts; treat the token as sensitive and bind it to the user server-side.

## LocationManager

Bot API 8.0+. Initialize before first use.

```js
const lm = tg.LocationManager;

lm.init(() => {
  if (!lm.isLocationAvailable) return;

  if (!lm.isAccessGranted) {
    lm.openSettings(); // must be called from a user gesture
    return;
  }

  lm.getLocation((location) => {
    if (!location) return; // permission denied
    console.log(location.latitude, location.longitude);
  });
});
```

Properties: `isInited`, `isLocationAvailable`, `isAccessRequested`, `isAccessGranted`.

Methods:

| Method | Notes |
|---|---|
| `init([callback])` | Callback receives no documented arguments. |
| `getLocation(callback)` | Required callback; `null` on denied access, otherwise `LocationData`. |
| `openSettings()` | Opens location settings for bots; requires user interaction. |

The documented method is `openSettings()`. There is no `openLocationSettings()` or `openHelpGuide()`, and there is no accuracy enum in the docs.

`LocationData`:

| Field | Type | Notes |
|---|---|---|
| `latitude` | Float | Always present |
| `longitude` | Float | Always present |
| `altitude` | Float or null | Meters |
| `course` | Float or null | Degrees; 0 = north |
| `speed` | Float or null | m/s |
| `horizontal_accuracy` | Float or null | Meters |
| `vertical_accuracy` | Float or null | Meters |
| `course_accuracy` | Float or null | Degrees |
| `speed_accuracy` | Float or null | m/s |

Events: `locationManagerUpdated` (none), `locationRequested` (`{ locationData }`).

## QR scanner

The docs expose methods on `WebApp`; there is no `QRScanner` object and no `openScanQrPopup`.

| Method | Notes |
|---|---|
| `showScanQrPopup(params[, callback])` | Bot API 6.4+. `params.text` is 0-64 characters. Callback receives the QR text; return `true` to close the popup. |
| `closeScanQrPopup()` | Bot API 6.4+. Close after receiving valid data. |

Events:

| Event | Version | Payload |
|---|---|---|
| `qrTextReceived` | 6.4 | `{ data }` |
| `scanQrPopupClosed` | 7.7 | none |

```js
tg.showScanQrPopup({ text: 'Scan the order code' }, (data) => {
  if (isValidOrderCode(data)) {
    handleCode(data);
    return true; // close the popup
  }
  return false;
});
```

Platform support is not documented. Handle the user closing the popup and invalid codes.

## Motion sensors

Bot API 8.0+. All three objects expose `isStarted`, a `start(params[, callback])`, a `stop([callback])`, and update events. `refresh_rate` is 20-1000 ms, defaults to 1000 ms, and may not be honored on all platforms.

| Object | Values | Units | Update event |
|---|---|---|---|
| `Accelerometer` | `x`, `y`, `z` | m/s² | `accelerometerChanged` |
| `Gyroscope` | `x`, `y`, `z` | rad/s | `gyroscopeChanged` |
| `DeviceOrientation` | `absolute`, `alpha`, `beta`, `gamma` | radians | `deviceOrientationChanged` |

Events per sensor: `<name>Started`, `<name>Stopped`, `<name>Changed`, `<name>Failed`. The update event is `Changed`, not `Updated`. Failure payload: `{ error: "UNSUPPORTED" }`.

`DeviceOrientation.start()` accepts `need_absolute` (default `false`). Absolute orientation may still be unavailable; check `DeviceOrientation.absolute`. Do not assume `need_absolute: true` succeeds.

```js
if (tg.isVersionAtLeast('8.0')) {
  tg.onEvent('accelerometerChanged', () => {
    console.log(tg.Accelerometer.x, tg.Accelerometer.y, tg.Accelerometer.z);
  });
  tg.onEvent('accelerometerFailed', ({ error }) => console.warn(error));
  tg.Accelerometer.start({ refresh_rate: 100 });
}
```

The docs do not document a permission requirement for sensors and do not connect them to `requestWriteAccess`.

## HapticFeedback

Bot API 6.1+. Methods are chainable.

```js
tg.HapticFeedback.impactOccurred('light');
tg.HapticFeedback.notificationOccurred('success');
tg.HapticFeedback.selectionChanged();
```

| Method | Accepted values |
|---|---|
| `impactOccurred(style)` | `light`, `medium`, `heavy`, `rigid`, `soft` |
| `notificationOccurred(type)` | `error`, `success`, `warning` |
| `selectionChanged()` | none |

Use `selectionChanged()` only when the selection changes, not when the user confirms it. The docs do not document iOS/Android/Desktop fallbacks or haptic events.

## Clipboard

`readTextFromClipboard([callback])` is Bot API 6.4+ and requires a user gesture. Event `clipboardTextReceived` has payload `{ data }`; `data` is an empty string for non-text content and `null` if clipboard access is unavailable.

## Common mistakes

| Mistake | Fix |
|---|---|
| Calling `CloudStorage.clear()` | It does not exist; remove keys individually |
| Assuming CloudStorage values can exceed 4096 chars | Split or use your backend |
| Using DeviceStorage for secrets | Use SecureStorage |
| Assuming a support flag for Device/SecureStorage | No documented support property; handle errors |
| Calling biometrics without `init()` | Call `init` first |
| Treating `reason` as required | It is optional, 0-128 chars |
| Claiming biometrics are private-chat-only as a documented rule | The docs do not state that; enforce your own policy |
| Calling `LocationManager.openLocationSettings()` | Use `openSettings()` |
| Calling `openScanQrPopup` or `new QRScanner` | Use `showScanQrPopup` / `closeScanQrPopup` |
| Listening for `accelerometerUpdated` | Use `accelerometerChanged` |
| Expecting `deviceOrientationChanged` to carry values | Read `this.alpha/beta/gamma` |
| Ignoring sensor `UNSUPPORTED` failures | Handle the failure event and provide a fallback |
| Using `notificationOccurred` for selection | Use `selectionChanged()` |
