#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname -- "$SCRIPT_DIR")"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env.production}"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT_DIR/compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

[[ -f "$ENV_FILE" ]] || die "$ENV_FILE not found"
[[ -f "$COMPOSE_FILE" ]] || die "$COMPOSE_FILE not found"
[[ "$RETENTION_DAYS" =~ ^[0-9]+$ ]] || die "RETENTION_DAYS must be a number"
command -v docker >/dev/null 2>&1 || die "docker is required"

COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
umask 077

timestamp="$(date -u +%Y%m%d-%H%M%S)"
final_file="$BACKUP_DIR/milly-$timestamp.dump"
tmp_file="$BACKUP_DIR/.milly-$timestamp.dump.tmp"

if ! "${COMPOSE[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' >"$tmp_file"; then
    rm -f "$tmp_file"
    die "pg_dump failed"
fi

mv "$tmp_file" "$final_file"
chmod 600 "$final_file"
find "$BACKUP_DIR" -type f -name 'milly-*.dump' -mtime +"$RETENTION_DAYS" -delete

printf 'Backup written: %s (%s)\n' "$final_file" "$(du -h "$final_file" | cut -f1)"
