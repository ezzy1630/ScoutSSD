#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
PROJECT_NAME="${COMPOSE_PROJECT_NAME:-$(basename "$ROOT_DIR" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-')}"
POSTGRES_CONTAINER="${PROJECT_NAME}-postgres-1"

export AUTO_SUBMIT_ENABLED=false
export SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
export SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT=false
export SCOUTSCHOLAR_SUPERVISOR_ENABLED=false
export SCOUTSCHOLAR_BUILD_MODE=true
export SCOUTSCHOLAR_SAFE_MODE=true

if docker ps -a --format '{{.Names}}' | grep -qx "$POSTGRES_CONTAINER"; then
  docker start "$POSTGRES_CONTAINER" >/dev/null
else
  docker compose up -d postgres
fi
