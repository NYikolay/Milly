#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname -- "$SCRIPT_DIR")"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env.production}"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT_DIR/compose.prod.yml}"
STAGING="${STAGING:-0}"
FORCE_RENEW="${FORCE_RENEW:-0}"

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

wait_for_http() {
    local url="$1"
    local attempts="${2:-60}"
    local i
    for ((i = 1; i <= attempts; i++)); do
        if curl -fsS "$url" >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    return 1
}

wait_for_https() {
    local url="$1"
    local domain="$2"
    local attempts="${3:-60}"
    local i
    for ((i = 1; i <= attempts; i++)); do
        if curl -kfsS --resolve "$domain:443:127.0.0.1" "$url" >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    return 1
}

[[ -f "$ENV_FILE" ]] || die "$ENV_FILE not found"
[[ -f "$COMPOSE_FILE" ]] || die "$COMPOSE_FILE not found"
command -v docker >/dev/null 2>&1 || die "docker is required"
command -v curl >/dev/null 2>&1 || die "curl is required"

set -a
source "$ENV_FILE"
set +a

: "${DOMAIN:?DOMAIN is required in $ENV_FILE}"
: "${ACME_EMAIL:?ACME_EMAIL is required in $ENV_FILE}"
DOMAIN="${DOMAIN,,}"
export DOMAIN

COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")

"${COMPOSE[@]}" up -d --build nginx

if ! wait_for_http "http://127.0.0.1/nginx-health"; then
    "${COMPOSE[@]}" logs nginx || true
    die "nginx did not become healthy"
fi

if [[ "$FORCE_RENEW" != "1" ]] && "${COMPOSE[@]}" run --rm --no-deps --entrypoint sh certbot -c "test -s /etc/letsencrypt/live/$DOMAIN/fullchain.pem"; then
    echo "Certificate for $DOMAIN already exists; restarting nginx"
    "${COMPOSE[@]}" restart nginx
    if ! wait_for_https "https://$DOMAIN/nginx-health" "$DOMAIN"; then
        die "existing certificate found but HTTPS health check did not pass"
    fi
    exit 0
fi

certbot_args=(
    certonly
    --webroot
    -w /var/www/certbot
    -d "$DOMAIN"
    --email "$ACME_EMAIL"
    --agree-tos
    --no-eff-email
    --non-interactive
)

if [[ "$STAGING" == "1" ]]; then
    certbot_args+=(--staging)
fi
if [[ "$FORCE_RENEW" == "1" ]]; then
    certbot_args+=(--force-renewal)
fi

"${COMPOSE[@]}" run --rm --no-deps --entrypoint certbot certbot "${certbot_args[@]}"

"${COMPOSE[@]}" restart nginx

if ! wait_for_https "https://$DOMAIN/nginx-health" "$DOMAIN"; then
    die "certificate issued but HTTPS health check did not pass"
fi

if [[ "$STAGING" == "1" ]]; then
    cat <<EOF
Staging certificate issued. Before production issuance run:
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" down
  docker volume rm milly_certbot-conf
  ./deploy/init-letsencrypt.sh
EOF
fi

printf '\nNext: docker compose --env-file %s -f %s up -d --build\n' "$ENV_FILE" "$COMPOSE_FILE"
