#!/usr/bin/env bash
set -euo pipefail

TARGET="${1:-all}"
BACKEND_DIR="/opt/gjob/GJobBackend"
FRONTEND_DIR="/opt/gjob/GJobFrontend"

if [ "$TARGET" = "all" ] || [ "$TARGET" = "backend" ]; then
  echo "==> Pulling GJobBackend..."
  git -C "$BACKEND_DIR" pull --ff-only
  echo "==> Building gjob-backend (sequential)..."
  docker compose -f "$BACKEND_DIR/docker-compose.prod.yml" build gjob-backend
  docker compose -f "$BACKEND_DIR/docker-compose.prod.yml" up -d gjob-backend
fi

if [ "$TARGET" = "all" ] || [ "$TARGET" = "frontend" ]; then
  echo "==> Pulling GJobFrontend..."
  git -C "$FRONTEND_DIR" pull --ff-only
  echo "==> Building gjob-nginx / Frontend SPA (sequential)..."
  docker compose -f "$BACKEND_DIR/docker-compose.prod.yml" build gjob-nginx
  docker compose -f "$BACKEND_DIR/docker-compose.prod.yml" up -d gjob-nginx
fi

echo "==> Pruning dangling build cache & images to protect 30GB SSD..."
docker image prune -f
docker builder prune -f

docker compose -f "$BACKEND_DIR/docker-compose.prod.yml" ps
