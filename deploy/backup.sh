#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="${BACKUP_ROOT:-/opt/gjob/backups}"
BACKEND_DIR="/opt/gjob/GJobBackend"
RETENTION_DAYS="${RETENTION_DAYS:-7}"
STAMP="$(date -u +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_ROOT"

echo "[backup] Dumping PostgreSQL database..."
docker exec gjob-postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
  | gzip > "$BACKUP_ROOT/db_${STAMP}.sql.gz"

echo "[backup] Archiving uploads/ directory..."
tar -czf "$BACKUP_ROOT/uploads_${STAMP}.tar.gz" -C "$BACKEND_DIR" uploads

echo "[backup] Removing backups older than ${RETENTION_DAYS} days..."
find "$BACKUP_ROOT" -type f \( -name 'db_*.sql.gz' -o -name 'uploads_*.tar.gz' \) -mtime +"$RETENTION_DAYS" -delete

echo "[backup] Completed: $BACKUP_ROOT/db_${STAMP}.sql.gz & uploads_${STAMP}.tar.gz"
