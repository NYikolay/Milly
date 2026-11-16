# initData Validation and Security

Source: https://core.telegram.org/bots/webapps (reviewed 2026-10-29). This file covers the documented validation algorithms plus clearly marked implementation choices.

## Trust model

- `Telegram.WebApp.initData` is a raw query string. Send it to your backend exactly as received.
- `Telegram.WebApp.initDataUnsafe` is a convenience object. The docs explicitly say it must not be trusted for server authorization.
- Validate the signature first; only then parse and use `user`, `chat`, `start_param`, and other fields.
- Use `user.id` as the stable authorization subject. Do not use `username`, names, or `photo_url` as identity keys.
- Keep the bot token on the server. A third party can validate with the Ed25519 `signature` and your `bot_id` without the token.
- `initData` is empty for keyboard-button and inline-mode launches. Those flows cannot use initData authentication.

## Bot-token validation (HMAC-SHA-256)

The documented algorithm:

1. Parse `initData` as query parameters.
2. Build the **data-check-string**: all received fields except `hash`, sorted alphabetically, formatted as `key=<value>`, joined with a line feed (`\n`, 0x0A), with no trailing line feed.
3. Derive the secret key: `HMAC-SHA256(key="WebAppData", message=<bot_token>)`.
4. Compute `HMAC-SHA256(key=<secret_key>, message=<data-check-string>)`.
5. Hex-encode and compare with the received `hash` in constant time.

Critical detail: for HMAC validation, exclude **only `hash`**. Do not exclude `signature`. Current clients include `signature` in init data, and the hash covers all passed parameters. Removing it breaks validation. The `signature` field itself signs all fields except `hash` and `signature`; that exclusion applies to the Ed25519 check, not the bot-token HMAC check.

The docs do not explicitly state URL-decoding rules or trailing-newline behavior. Use the decoded query values as parsed by your language's query parser, do not re-encode them, and do not append a trailing newline. These are implementation choices consistent with the documented examples.

### Node.js implementation

```js
import crypto from 'node:crypto';

const DEFAULT_MAX_AGE_SECONDS = 600;
const MAX_CLOCK_SKEW_SECONDS = 60;

export function verifyInitData(rawInitData, botToken, options = {}) {
  if (typeof rawInitData !== 'string' || rawInitData.length === 0) {
    throw new Error('Missing initData');
  }

  const params = new URLSearchParams(rawInitData);
  const receivedHash = params.get('hash');
  if (!receivedHash || !/^[0-9a-f]{64}$/i.test(receivedHash)) {
    throw new Error('Missing or malformed hash');
  }

  // Reject duplicate keys: initData is a flat query string.
  for (const key of new Set(params.keys())) {
    if (params.getAll(key).length > 1) throw new Error(`Duplicate field: ${key}`);
  }

  // HMAC: exclude only "hash". Keep "signature" in the string.
  const entries = [...params.entries()]
    .filter(([key]) => key !== 'hash')
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));

  const dataCheckString = entries.map(([key, value]) => `${key}=${value}`).join('\n');

  const secretKey = crypto
    .createHmac('sha256', 'WebAppData')
    .update(botToken)
    .digest();

  const expectedHash = crypto
    .createHmac('sha256', secretKey)
    .update(dataCheckString)
    .digest();

  const received = Buffer.from(receivedHash, 'hex');
  if (
    received.length !== expectedHash.length ||
    !crypto.timingSafeEqual(received, expectedHash)
  ) {
    throw new Error('Invalid hash');
  }

  const authDate = Number(params.get('auth_date'));
  const now = options.now ?? Math.floor(Date.now() / 1000);
  const maxAge = options.maxAgeSeconds ?? DEFAULT_MAX_AGE_SECONDS;

  if (
    !Number.isInteger(authDate) ||
    authDate < now - maxAge ||
    authDate > now + MAX_CLOCK_SKEW_SECONDS
  ) {
    throw new Error('Stale initData');
  }

  const parseJson = (key) => {
    const value = params.get(key);
    return value ? JSON.parse(value) : null;
  };

  const user = parseJson('user');
  if (user && !Number.isSafeInteger(user.id)) {
    throw new Error('Invalid user id');
  }

  return {
    user,
    chat: parseJson('chat'),
    receiver: parseJson('receiver'),
    authDate,
    queryId: params.get('query_id') ?? null,
    startParam: params.get('start_param') ?? null,
    data: params,
  };
}
```

`auth_date` freshness is recommended by the docs but no TTL is prescribed. Pick a short window, make it configurable, and document it. If you support long-lived sessions, issue your own session cookie/token after validation instead of re-validating old initData forever.

### Replay protection

The docs do not discuss replay attacks or one-time nonces. `query_id` is a session identifier for `answerWebAppQuery`, not a documented replay nonce; do not require it or use it as the only replay defense. If you add replay protection, key it on the validated `hash` with a TTL equal to or slightly longer than your `auth_date` window:

```js
const replayKey = `tg:init:${receivedHash.toLowerCase()}`;
const firstUse = await redis.set(replayKey, '1', { NX: true, EX: maxAge + 60 });
if (!firstUse) throw new Error('Replayed initData');
```

This is optional and is an implementation choice. Some legitimate flows may re-open the same initData; measure before enabling.

## Third-party validation (Ed25519)

Use this when a service receives init data but does not have the bot token. The caller provides raw `initData` plus the `bot_id`.

Documented algorithm:

1. Build the data-check-string: all received fields **except `hash` and `signature`**, sorted alphabetically, `key=<value>`, joined by `\n`, no trailing newline.
2. Prepend `bot_id:WebAppData` followed by a line feed.
3. Verify the base64url-encoded Ed25519 `signature` with Telegram's public key.
4. Additionally validate `auth_date`.

Published public keys (hex):

| Environment | Ed25519 public key |
|---|---|
| Test | `40055058a4ee38156a06562e52eece92a771bcd8346a8c4615cb7376eddf72ec` |
| Production | `e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d` |

The docs publish these keys directly. They do not document a key-retrieval endpoint, rotation, key IDs, or JWKS. Pin the key for the environment you are in.

### Node.js implementation

```js
import crypto from 'node:crypto';

const TEST_PUBLIC_KEY = '40055058a4ee38156a06562e52eece92a771bcd8346a8c4615cb7376eddf72ec';
const PROD_PUBLIC_KEY = 'e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d';

function ed25519PublicKeyFromHex(hex) {
  const prefix = Buffer.from('302a300506032b6570032100', 'hex'); // SPKI prefix
  return crypto.createPublicKey({
    key: Buffer.concat([prefix, Buffer.from(hex, 'hex')]),
    format: 'der',
    type: 'spki',
  });
}

export function verifyInitDataThirdParty(rawInitData, botId, options = {}) {
  const params = new URLSearchParams(rawInitData);
  const signature = params.get('signature');
  if (!signature) throw new Error('Missing signature');

  const entries = [...params.entries()]
    .filter(([key]) => key !== 'hash' && key !== 'signature')
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));

  const dataCheckString =
    `${botId}:WebAppData\n` +
    entries.map(([key, value]) => `${key}=${value}`).join('\n');

  const publicKey = ed25519PublicKeyFromHex(
    options.test ? TEST_PUBLIC_KEY : PROD_PUBLIC_KEY,
  );

  const valid = crypto.verify(
    null,
    Buffer.from(dataCheckString, 'utf8'),
    publicKey,
    Buffer.from(signature, 'base64url'),
  );

  if (!valid) throw new Error('Invalid signature');

  const authDate = Number(params.get('auth_date'));
  const now = options.now ?? Math.floor(Date.now() / 1000);
  const maxAge = options.maxAgeSeconds ?? 600;
  if (!Number.isInteger(authDate) || authDate < now - maxAge) {
    throw new Error('Stale initData');
  }

  return { valid: true, authDate };
}
```

## Field coverage summary

| Check | Excluded from data-check-string | Extra prefix |
|---|---|---|
| Bot HMAC (`hash`) | `hash` only | none |
| Ed25519 (`signature`) | `hash` and `signature` | `<bot_id>:WebAppData\n` |

All other received fields, including `auth_date`, `query_id`, `chat_join_request_query_id`, `user`, and `chat`, are covered when present.

## Session pattern

1. Client sends raw `initData` over HTTPS to `POST /auth/telegram`.
2. Server validates HMAC (or Ed25519), checks `auth_date`, optionally checks replay.
3. Server loads or creates the user by `user.id`.
4. Server issues its own short-lived session (HttpOnly/Secure/SameSite cookie or a signed token).
5. Subsequent API calls use your session, not client-supplied user IDs or `initDataUnsafe`.

```js
app.post('/auth/telegram', async (req, res) => {
  try {
    const { user } = verifyInitData(req.body.initData, process.env.BOT_TOKEN);
    if (!user) return res.status(401).json({ error: 'No user data' });

    const account = await db.users.upsert({ telegramId: user.id, profile: user });
    const session = await createSession(account.id);

    res.cookie('session', session, {
      httpOnly: true,
      secure: true,
      sameSite: 'lax',
      path: '/',
      maxAge: 7 * 24 * 60 * 60 * 1000,
    });
    res.json({ user: account });
  } catch {
    res.status(401).json({ error: 'Unauthorized' });
  }
});
```

## `sendData` and `web_app_data`

`sendData(data)` is available only for keyboard-button Mini Apps. It sends a service message to the bot, max 4096 bytes, and closes the app. The resulting `WebAppData` object has `data` and `button_text`, both of which the docs warn may contain arbitrary values from a bad client. Treat the payload as untrusted input: validate JSON shape, lengths, and business rules, and do not grant entitlements from it without server-side checks.

## Common pitfalls

| Pitfall | Consequence | Fix |
|---|---|---|
| Removing `signature` for HMAC | New clients fail validation | Remove only `hash` |
| Removing `hash` and `signature` for HMAC | Same failure | Only Ed25519 excludes both |
| Comparing hashes with `===` | Timing leak | Use constant-time comparison |
| Parsing `user` before validating | Attacker-controlled identity | Validate first, then parse |
| Requiring `query_id` | Valid launches without it are rejected | Treat it as optional |
| Using `query_id` as a replay nonce | Not documented as unique/one-time | Use `hash` or no replay cache |
| Long or unlimited `auth_date` acceptance | Stolen old initData works forever | Short configurable window |
| Trusting `initDataUnsafe` | Forged identity | Server-side validation only |
| Sending the bot token to the client | Full bot compromise | Keep it server-side; use Ed25519 for third parties |
| Assuming `initData` exists everywhere | Keyboard/inline-mode launches have empty data | Branch by launch path |

## Validation checklist

- [ ] Raw `initData` sent over HTTPS, not reconstructed client-side.
- [ ] Hash built from all fields except `hash`; `signature` kept for HMAC.
- [ ] Secret key derived as HMAC-SHA256("WebAppData", bot token).
- [ ] Constant-time hex comparison.
- [ ] `auth_date` window enforced; clock skew small and explicit.
- [ ] `user.id` validated as an integer before use.
- [ ] Optional replay cache keyed on `hash`, not `query_id`.
- [ ] Third-party Ed25519 path removes `hash` and `signature`, prepends `bot_id:WebAppData\n`, and uses the correct environment key.
- [ ] Keyboard-button and inline-mode launches handled without initData auth.
- [ ] `web_app_data` payloads validated as untrusted.
