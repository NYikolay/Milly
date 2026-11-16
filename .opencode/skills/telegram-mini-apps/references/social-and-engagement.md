# Sharing, Downloads, Contacts, Home Screen, Emoji Status, Chat Requests

Source: https://core.telegram.org/bots/webapps (reviewed 2026-10-29).

## shareToStory

`shareToStory(media_url[, params])` - Bot API 7.8+.

- `media_url` must be an HTTPS URL; it opens the native story editor.
- `params` is `StoryShareParams`:
  - `text`: 0-200 characters for regular users, 0-2048 for Premium.
  - `widget_link`: `StoryWidgetLink` with required `url` and optional `name` (0-48 characters). Only Premium users can post stories with links.
- No callback, success event, or error values are documented. Completion is not observable.

```js
tg.shareToStory('https://cdn.example.com/story.jpg', {
  text: 'My result',
  widget_link: { url: 'https://t.me/example_bot/app', name: 'Open app' },
});
```

## shareMessage

`shareMessage(msg_id[, callback])` - Bot API 8.0+.

- Opens a dialog allowing the user to share a message provided by the bot.
- `msg_id` must belong to a `PreparedInlineMessage` previously created with Bot API `savePreparedInlineMessage`.
- Callback receives a **boolean**: whether the message was sent. The docs do not document a `preparedMessageId` result.

Events:

| Event | Payload |
|---|---|
| `shareMessageSent` | none |
| `shareMessageFailed` | `{ error }` with `UNSUPPORTED`, `MESSAGE_EXPIRED`, `MESSAGE_SEND_FAILED`, `USER_DECLINED`, `UNKNOWN_ERROR` |

```js
tg.shareMessage(preparedMessageId, (sent) => {
  if (!sent) console.log('Not shared');
});
```

## downloadFile

`downloadFile(params[, callback])` - Bot API 8.0+.

`DownloadFileParams`:

| Field | Required | Notes |
|---|---|---|
| `url` | Yes | HTTPS URL of the file |
| `file_name` | Yes | Suggested file name |

- Callback receives a **boolean**: whether the user accepted the download request. It fires when the popup closes.
- Event `fileDownloadRequested` has `{ status }` with only `downloading` or `cancelled`. There is no documented `downloaded` or `failed` status and no completion event.
- For consistent downloads across platforms, the server should send:
  - `Content-Disposition: attachment; filename="<file_name>"`
  - `Access-Control-Allow-Origin: https://web.telegram.org`

```js
tg.downloadFile(
  { url: 'https://cdn.example.com/receipt.pdf', file_name: 'receipt.pdf' },
  (accepted) => {
    if (!accepted) console.log('User declined');
  },
);
```

## requestContact

`requestContact([callback])` - Bot API 6.9+.

- Shows a native popup asking for the user's phone number.
- Callback receives a **boolean**: whether the user shared the number.
- Event `contactRequested` has `{ status }` with `sent` or `cancelled`.
- The docs do not document a callback `response` object, nor `contact`, `auth_date`, or `hash` response fields. They also do not document how the bot receives the number. Verify the bot-side update for your Bot API version before relying on it.

```js
tg.requestContact((shared) => {
  if (!shared) return;
  // Verify the bot-side delivery/update flow for your Bot API version.
});
```

## requestWriteAccess

`requestWriteAccess([callback])` - Bot API 6.9+.

- Requests permission for the bot to send messages to the user.
- Callback receives a **boolean**: whether access was granted.
- Event `writeAccessRequested` has `{ status }` with `allowed` or `cancelled`.
- Related field: `WebAppUser.allows_write_to_pm` (Bot API 6.9+).

```js
tg.requestWriteAccess((allowed) => {
  if (!allowed) showManualInstructions();
});
```

## Home screen

Bot API 8.0+.

### addToHomeScreen()

Prompts the user to add the Mini App to the home screen.

- No callback is documented.
- `homeScreenAdded` fires after a successful add, if the device supports the event.
- The event may not fire if the device cannot determine installation status.

### checkHomeScreenStatus([callback])

Callback status values:

| Status | Meaning |
|---|---|
| `unsupported` | Feature not supported; cannot add |
| `unknown` | Supported, but installation status cannot be determined |
| `added` | Icon already added |
| `missed` | Icon not added |

Event `homeScreenChecked` has `{ status }` with the same values. There is no documented OS/client support matrix; use `unsupported`/`unknown` to branch.

```js
tg.checkHomeScreenStatus((status) => {
  if (status === 'missed') tg.addToHomeScreen();
});
```

## Emoji status

Bot API 8.0+.

### setEmojiStatus(custom_emoji_id[, params, callback])

- Opens a native dialog for the user to set the custom emoji as their status. It cannot set the status without user interaction.
- `params` is `EmojiStatusParams` with optional `duration` in seconds.
- Callback receives a **boolean**: whether the status was set.
- Events:
  - `emojiStatusSet` - none.
  - `emojiStatusFailed` - `{ error }` with `UNSUPPORTED`, `SUGGESTED_EMOJI_INVALID`, `DURATION_INVALID`, `USER_DECLINED`, `SERVER_ERROR`, `UNKNOWN_ERROR`.
  - `emojiStatusAccessRequested` - `{ status }` with `allowed` or `cancelled`.

### requestEmojiStatusAccess([callback])

- Requests permission for the bot to manage the user's emoji status.
- Callback receives a boolean.
- After obtaining access, the bot can use Bot API `setUserEmojiStatus` for programmatic changes.

```js
tg.setEmojiStatus(customEmojiId, { duration: 86400 }, (set) => {
  if (!set) console.log('Not set');
});
```

## requestChat

`requestChat(req_id[, callback])` - Bot API 9.6+.

- Opens a dialog allowing the user to select an existing chat or create a new one.
- `req_id` must belong to a `PreparedKeyboardButton` previously created with Bot API `savePreparedKeyboardButton`.
- Callback receives a boolean. The docs describe it as "whether the message was successfully sent" even though the method is about choosing a chat; preserve that wording when in doubt.
- No requestChat-specific event is documented.
- Platform support is not documented.

## Common mistakes

| Mistake | Fix |
|---|---|
| Expecting `shareToStory` to confirm posting | No callback/event is documented |
| Passing a non-HTTPS story media URL | Use HTTPS |
| Passing arbitrary `msg_id` to `shareMessage` | Create a `PreparedInlineMessage` first |
| Expecting `shareMessage` callback to return a prepared message ID | It returns a boolean |
| Waiting for a `downloaded` status | Only `downloading` and `cancelled` are documented |
| Omitting CORS/Content-Disposition for downloads | Add both headers |
| Treating `requestContact` as returning contact JSON | The documented callback is a boolean; the bot gets the contact through its own flow |
| Assuming home-screen support | Check `checkHomeScreenStatus` |
| Calling `setEmojiStatus` without user interaction | It opens a native dialog by design |
| Passing an arbitrary `req_id` to `requestChat` | Create a `PreparedKeyboardButton` first |
