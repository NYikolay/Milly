# Payments: Telegram Stars and Invoices

Sources: https://core.telegram.org/bots/webapps, https://core.telegram.org/bots/payments, https://core.telegram.org/bots/payments-stars, https://core.telegram.org/bots/api (reviewed 2026-10-29).

## Currency rules

| Goods type | Currency | Provider token |
|---|---|---|
| Digital goods/services sold inside Telegram | Telegram Stars (`XTR`) only | Not needed; current `createInvoiceLink` page says pass an empty string, while the Bot API 7.4 changelog says it must be omitted. Follow the API version you target; both statements exist. |
| Physical goods/services | Fiat currencies via a payment provider | Provider token from BotFather |

Digital goods inside Telegram must use Stars regardless of payment options outside Telegram. Other currencies or third-party providers for digital goods can prevent mobile users from seeing the bot or Mini App. The bot must respond to `/paysupport` and process payment-support requests.

## Flow

1. Bot creates an invoice link with `createInvoiceLink`.
2. Mini App opens it with `Telegram.WebApp.openInvoice(url[, callback])`.
3. User pays in Telegram's invoice UI.
4. Mini App receives the callback status and/or the `invoiceClosed` event.
5. Bot receives `pre_checkout_query` and must answer within 10 seconds.
6. Bot receives `successful_payment` only after a successful payment.
7. Grant the entitlement only after `successful_payment`, idempotently.

The Mini App callback is a UI signal, not proof of payment. Never grant goods from the client status alone.

## Creating an invoice link

`createInvoiceLink` returns the invoice link as a String.

Key parameters for Stars:

| Parameter | Required | Stars notes |
|---|---|---|
| `title` | Yes | 1-32 characters. |
| `description` | Yes | 1-255 characters. |
| `payload` | Yes | 1-128 bytes; your internal order reference. |
| `currency` | Yes | `"XTR"`. |
| `provider_token` | Optional | Empty string for Stars (or omitted, per the 7.4 changelog). |
| `prices` | Yes | Exactly one `LabeledPrice` for Stars; amount is an integer number of Stars. |
| `subscription_period` | Optional | Must be `2592000` (30 days); requires `XTR`; subscription price max 10,000 Stars. |
| `max_tip_amount` | Optional | Not supported for Stars. |
| `need_name`, `need_phone_number`, `need_email`, `need_shipping_address`, `send_phone_number_to_provider`, `send_email_to_provider`, `is_flexible` | Optional | Ignored for Stars. |
| `business_connection_id` | Optional | Stars only. |

```js
async function createStarsInvoice(order) {
  return callBotApi('createInvoiceLink', {
    title: order.title.slice(0, 32),
    description: order.description.slice(0, 255),
    payload: `order:${order.id}`, // 1-128 bytes
    currency: 'XTR',
    provider_token: '',
    prices: [{ label: order.title.slice(0, 32), amount: order.stars }],
  });
}
```

Stars one-time invoice minimum/maximum amounts are not specified in the consulted docs. Subscription price is capped at 10,000 Stars.

## Opening the invoice

```js
const tg = window.Telegram.WebApp;

function pay(invoiceUrl) {
  return new Promise((resolve) => {
    tg.openInvoice(invoiceUrl, (status) => {
      // paid | cancelled | failed | pending
      resolve(status);
    });
  });
}

tg.onEvent('invoiceClosed', ({ url, status }) => {
  // Keep UI in sync, but do not grant entitlements here.
  updateOrderUi(status);
});
```

`invoiceClosed` payload: `{ url, status }`.

| Status | Meaning | Action |
|---|---|---|
| `paid` | Invoice paid successfully | Show processing; wait for the bot's `successful_payment` before granting |
| `cancelled` | User closed without paying | Keep the order unpaid; allow retry |
| `failed` | Payment attempt failed | Offer a retry or a fresh link |
| `pending` | Payment still processing | Bot receives `successful_payment` when it completes |

The docs do not specify whether the callback and event both fire, whether a second event arrives after `pending`, or whether `openInvoice` closes the app. Do not depend on those details.

## Pre-checkout

When the user confirms payment, Telegram sends an update with `pre_checkout_query`. Answer with `answerPreCheckoutQuery` within 10 seconds.

```js
if (update.pre_checkout_query) {
  const q = update.pre_checkout_query;
  const order = await orders.byPayload(q.invoice_payload);
  const ok = Boolean(order) && order.status === 'open' && q.currency === 'XTR';

  await callBotApi('answerPreCheckoutQuery', {
    pre_checkout_query_id: q.id,
    ok,
    ...(ok ? {} : { error_message: 'This order is no longer available.' }),
  });
  return;
}
```

Answering pre-checkout does not guarantee payment. Grant only after `successful_payment`.

## successful_payment

After payment succeeds, the bot receives a message containing `successful_payment` (not a separate update type). Important fields:

| Field | Meaning |
|---|---|
| `currency` | `XTR` for Stars. |
| `total_amount` | Amount in the smallest unit; for Stars, the number of Stars. |
| `invoice_payload` | Your payload from the invoice. |
| `telegram_payment_charge_id` | Telegram charge identifier; store it and use it for idempotency/refunds. |
| `provider_payment_charge_id` | Provider charge identifier; may be empty for Stars. |
| `subscription_expiration_date` | Optional; recurring payments only. |
| `is_recurring` | Optional; true for subscription renewals. |
| `is_first_recurring` | Optional; true for the first subscription payment. |

```js
const payment = update.message?.successful_payment;
if (!payment) return;

const order = await orders.byPayload(payment.invoice_payload);
if (!order || payment.currency !== 'XTR' || payment.total_amount !== order.stars) {
  return; // do not grant
}

const inserted = await payments.insertIgnore({
  chargeId: payment.telegram_payment_charge_id,
  orderId: order.id,
  userId: update.message.from.id,
  stars: payment.total_amount,
  subscriptionExpirationDate: payment.subscription_expiration_date ?? null,
  isRecurring: Boolean(payment.is_recurring),
});

if (inserted) await grantEntitlement(order.id, payment);
```

Use `telegram_payment_charge_id` as the unique idempotency key. Verify `currency`, `total_amount`, and `invoice_payload` against your stored order.

## Subscriptions

- `subscription_period` currently only accepts `2592000` (30 days).
- Requires `currency: "XTR"`.
- Subscription price must not exceed 10,000 Stars.
- Any number of subscriptions can be active, including multiple concurrent subscriptions from the same user.
- Renewals arrive as further `successful_payment` updates with `is_recurring: true`; the expiration is in `subscription_expiration_date`.
- Bot API 8.0 added `subscription_period`, `business_connection_id`, the subscription fields on `SuccessfulPayment`, and `editUserStarSubscription`.
- Bot API 10.2 (July 2026, Bot API changelog) adds subscription-update notifications (`BotSubscriptionUpdated`).

## Refunds and support

- Refund Stars with `refundStarPayment({ user_id, telegram_payment_charge_id })`.
- Store the charge ID; it is required for refunds.
- Implement `/paysupport` and handle payment-support requests.
- Physical-goods refunds/chargebacks are handled by the developer, provider, and banks, not Telegram.

## answerWebAppQuery (inline button, menu button, attachment menu)

The bot can send a message on behalf of the user and close the Mini App:

```js
await callBotApi('answerWebAppQuery', {
  web_app_query_id: initData.query_id,
  result: {
    type: 'article',
    id: 'order-123',
    title: 'Order created',
    input_message_content: {
      message_text: 'Order #123 created',
    },
  },
});
```

- Requires `query_id` from init data.
- `result` is an `InlineQueryResult`; the Bot API documents about 20 supported types.
- Returns `SentWebAppMessage` on success.
- Inline-mode and direct-link Mini Apps have no chat access; inline mode uses `switchInlineQuery` instead.

## Common mistakes

| Mistake | Fix |
|---|---|
| Granting goods from the Mini App `paid` status | Wait for `successful_payment` on the bot |
| Charging digital goods in fiat | Use Telegram Stars (`XTR`) |
| Multiple price items for Stars | Send exactly one `LabeledPrice` |
| Tips or shipping fields for Stars | They are unsupported/ignored |
| Provider token for Stars | Use an empty string or omit it; never a fiat provider token |
| Answering pre-checkout late | Respond within 10 seconds |
| Non-idempotent fulfillment | Use `telegram_payment_charge_id` as a unique key |
| Trusting `invoice_payload` alone | Match it to a stored order and verify amount/currency |
| Forgetting `/paysupport` | Implement it; required for Stars |
| Using `subscription_period` values other than 2592000 | Only 30 days is currently accepted |

## Version notes

| Feature | Minimum version |
|---|---|
| `openInvoice`, `invoiceClosed`, `createInvoiceLink` | 6.1 |
| `answerWebAppQuery`, `SentWebAppMessage` | 6.0 |
| Stars currency `XTR` | 7.4 |
| Subscription support and `editUserStarSubscription` | 8.0 |
| Subscription max raised to 10,000 Stars | 9.0 |
| Subscription-change updates | 10.2 (Bot API changelog) |
