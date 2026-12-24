#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="${BACKUP_ROOT:-/opt/gjob/backups}"
BACKEND_DIR="/opt/gjob/GJobBackend"
RETENTION_DAYS="${RETENTION_DAYS:-7}"
STAMP="$(date -u +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_ROOT"

# Load POSTGRES_USER & POSTGRES_DB safely from .env
set -a
# shellcheck source=/dev/null
. "$BACKEND_DIR/.env"
set +a

PG_USER="${POSTGRES_USER:-gjob}"
PG_DB="${POSTGRES_DB:-gjob_db}"

echo "[backup] Dumping PostgreSQL database ($PG_DB)..."
docker exec gjob-postgres pg_dump -U "$PG_USER" -d "$PG_DB" --clean --if-exists \
  | gzip > "$BACKUP_ROOT/db_${STAMP}.sql.gz"

echo "[backup] Archiving uploads/ directory..."
tar -czf "$BACKUP_ROOT/uploads_${STAMP}.tar.gz" -C "$BACKEND_DIR" uploads

echo "[backup] Removing backups older than ${RETENTION_DAYS} days..."
find "$BACKUP_ROOT" -type f \( -name 'db_*.sql.gz' -o -name 'uploads_*.tar.gz' \) -mtime +"$RETENTION_DAYS" -delete

echo "[backup] Completed: $BACKUP_ROOT/db_${STAMP}.sql.gz & uploads_${STAMP}.tar.gz"
