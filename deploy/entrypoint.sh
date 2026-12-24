#!/usr/bin/env sh
set -eu

echo "[gjob-backend] Ensuring pgvector extension exists..."
python -c "
from sqlalchemy import text
from app.core.database import engine
with engine.begin() as conn:
    conn.execute(text('CREATE EXTENSION IF NOT EXISTS vector'))
"

echo "[gjob-backend] Running Alembic database migrations..."
alembic upgrade head

echo "[gjob-backend] Starting Uvicorn (single worker for in-memory WebSocket & rate limiter)..."
exec uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers 1 \
    --proxy-headers \
    --forwarded-allow-ips="*"
