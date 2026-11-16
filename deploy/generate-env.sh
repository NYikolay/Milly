#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname -- "$SCRIPT_DIR")"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env.production}"

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

gen_hex() {
    local bytes="$1"
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -hex "$bytes"
    else
        head -c "$bytes" /dev/urandom | od -An -tx1 | tr -d ' \n'
    fi
}

prompt() {
    local var="$1"
    local text="$2"
    local default="${3:-}"
    local value="${!var:-}"
    if [[ -z "$value" ]]; then
        if [[ -n "$default" ]]; then
            printf '%s [%s]: ' "$text" "$default" >&2
        else
            printf '%s: ' "$text" >&2
        fi
        IFS= read -r value || true
        if [[ -z "$value" ]]; then
            value="$default"
        fi
    fi
    printf -v "$var" '%s' "$value"
}

if [[ -f "$ENV_FILE" && "${FORCE:-0}" != "1" ]]; then
    die "$ENV_FILE already exists; set FORCE=1 to overwrite"
fi

prompt DOMAIN "Domain (no scheme, no path)" ""
prompt ACME_EMAIL "Let's Encrypt email" ""
prompt TELEGRAM_BOT_TOKEN "Telegram bot token" ""
prompt TELEGRAM_BOT_USERNAME "Telegram bot username (without @, optional)" ""
prompt ADMIN_USERNAME "Admin username" "admin"

POSTGRES_USER="${POSTGRES_USER:-milly}"
POSTGRES_DB="${POSTGRES_DB:-milly}"
NATS_USER="${NATS_USER:-milly}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-$(gen_hex 24)}"
REDIS_PASSWORD="${REDIS_PASSWORD:-$(gen_hex 24)}"
NATS_PASSWORD="${NATS_PASSWORD:-$(gen_hex 24)}"
BOT_WEBHOOK_SECRET="${BOT_WEBHOOK_SECRET:-$(gen_hex 32)}"
BOT_HMAC_SECRET="${BOT_HMAC_SECRET:-$(gen_hex 32)}"
AUTH_JWT_SECRET="${AUTH_JWT_SECRET:-$(gen_hex 32)}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-$(gen_hex 24)}"

TELEGRAM_BOT_USERNAME="${TELEGRAM_BOT_USERNAME#@}"
DOMAIN="${DOMAIN,,}"

[[ "$DOMAIN" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]] || die "invalid DOMAIN"
[[ "$DOMAIN" != *".."* ]] || die "invalid DOMAIN"
[[ "$ACME_EMAIL" == *"@"* ]] || die "invalid ACME_EMAIL"
[[ "$TELEGRAM_BOT_TOKEN" == *:* ]] || die "TELEGRAM_BOT_TOKEN must contain ':'"
[[ -n "$TELEGRAM_BOT_USERNAME" ]] || printf 'warning: TELEGRAM_BOT_USERNAME is empty; the Mini App bot link will be hidden\n' >&2
[[ "$POSTGRES_USER" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || die "invalid POSTGRES_USER"
[[ "$POSTGRES_DB" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || die "invalid POSTGRES_DB"
[[ "$NATS_USER" =~ ^[A-Za-z0-9._-]+$ ]] || die "invalid NATS_USER"
[[ "$POSTGRES_PASSWORD" =~ ^[A-Za-z0-9._~-]+$ ]] || die "POSTGRES_PASSWORD must be URL-safe"
[[ "$REDIS_PASSWORD" =~ ^[A-Za-z0-9._~-]+$ ]] || die "REDIS_PASSWORD must be URL-safe"
[[ "$NATS_PASSWORD" =~ ^[A-Za-z0-9._~-]+$ ]] || die "NATS_PASSWORD must be URL-safe"
[[ "$BOT_WEBHOOK_SECRET" =~ ^[A-Za-z0-9_-]{1,256}$ ]] || die "invalid BOT_WEBHOOK_SECRET"
[[ ${#BOT_HMAC_SECRET} -ge 32 ]] || die "BOT_HMAC_SECRET must be at least 32 characters"
[[ ${#AUTH_JWT_SECRET} -ge 32 ]] || die "AUTH_JWT_SECRET must be at least 32 characters"
[[ ${#ADMIN_PASSWORD} -ge 16 ]] || die "ADMIN_PASSWORD must be at least 16 characters"
[[ "$BOT_HMAC_SECRET" != *"change-me"* ]] || die "BOT_HMAC_SECRET must not contain 'change-me'"
[[ "$AUTH_JWT_SECRET" != *"change-me"* ]] || die "AUTH_JWT_SECRET must not contain 'change-me'"
[[ "$ADMIN_PASSWORD" != *"change-me"* ]] || die "ADMIN_PASSWORD must not contain 'change-me'"
[[ "$BOT_HMAC_SECRET" != "$AUTH_JWT_SECRET" ]] || die "BOT_HMAC_SECRET and AUTH_JWT_SECRET must differ"
[[ "$BOT_HMAC_SECRET" != "$TELEGRAM_BOT_TOKEN" ]] || die "BOT_HMAC_SECRET and TELEGRAM_BOT_TOKEN must differ"
[[ "$AUTH_JWT_SECRET" != "$TELEGRAM_BOT_TOKEN" ]] || die "AUTH_JWT_SECRET and TELEGRAM_BOT_TOKEN must differ"

mkdir -p "$(dirname -- "$ENV_FILE")"
umask 077
tmp_file="$(mktemp "${ENV_FILE}.tmp.XXXXXX")"
trap 'rm -f "$tmp_file"' EXIT

cat >"$tmp_file" <<EOF
DOMAIN=$DOMAIN
ACME_EMAIL=$ACME_EMAIL

POSTGRES_USER=$POSTGRES_USER
POSTGRES_PASSWORD=$POSTGRES_PASSWORD
POSTGRES_DB=$POSTGRES_DB

REDIS_PASSWORD=$REDIS_PASSWORD

NATS_USER=$NATS_USER
NATS_PASSWORD=$NATS_PASSWORD

TELEGRAM_BOT_TOKEN=$TELEGRAM_BOT_TOKEN
TELEGRAM_BOT_USERNAME=$TELEGRAM_BOT_USERNAME

BOT_WEBHOOK_SECRET=$BOT_WEBHOOK_SECRET
BOT_HMAC_SECRET=$BOT_HMAC_SECRET
AUTH_JWT_SECRET=$AUTH_JWT_SECRET

ADMIN_USERNAME=$ADMIN_USERNAME
ADMIN_PASSWORD=$ADMIN_PASSWORD

FORWARDED_ALLOW_IPS=172.30.0.10
LOG_LEVEL=INFO
DROP_PENDING_UPDATES=false
EOF

chmod 600 "$tmp_file"
mv "$tmp_file" "$ENV_FILE"
trap - EXIT

printf 'Wrote %s (mode 600)\n' "$ENV_FILE"
printf 'Next: STAGING=1 %s/deploy/init-letsencrypt.sh\n' "$ROOT_DIR"
