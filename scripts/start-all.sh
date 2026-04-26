#!/usr/bin/env bash
# scripts/start-all.sh
# Starts Docker Compose services + WSL2 browser-use.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "Starting Docker Compose services (postgres, dashboard)..."
cd "$PROJECT_ROOT"
docker compose up -d postgres dashboard

echo "Waiting for postgres to be healthy..."
timeout=30
until docker compose exec postgres pg_isready -U scoutscholar >/dev/null 2>&1 || [ $timeout -le 0 ]; do
  sleep 1
  timeout=$((timeout - 1))
done

if [ $timeout -le 0 ]; then
  echo "ERROR: postgres did not become healthy within 30 seconds"
  exit 1
fi
echo "Postgres is healthy."

echo "Starting browser-use in WSL2..."
exec "$SCRIPT_DIR/start-browser-use-wsl.sh"
