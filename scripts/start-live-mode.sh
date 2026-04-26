#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
PROJECT_NAME="${COMPOSE_PROJECT_NAME:-$(basename "$ROOT_DIR" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-')}"
POSTGRES_CONTAINER="${PROJECT_NAME}-postgres-1"

if [[ "${SCOUTSCHOLAR_LIVE_MODE_CONFIRM:-false}" != "true" ]]; then
  echo "Refusing to start live mode without SCOUTSCHOLAR_LIVE_MODE_CONFIRM=true" >&2
  exit 1
fi

export SCOUTSCHOLAR_BUILD_MODE=true
export SCOUTSCHOLAR_SAFE_MODE=true
export SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT="${SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT:-true}"
export SCOUTSCHOLAR_SUPERVISOR_ENABLED="${SCOUTSCHOLAR_SUPERVISOR_ENABLED:-true}"
export SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED="${SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED:-false}"

services=(postgres browser-use dashboard)
if [[ "${SCOUTSCHOLAR_START_N8N:-false}" == "true" ]]; then
  if [[ "${SCOUTSCHOLAR_N8N_CONFIRM:-false}" != "true" ]]; then
    echo "Refusing to start n8n in live mode without SCOUTSCHOLAR_N8N_CONFIRM=true" >&2
    exit 1
  fi
  services+=(n8n)
fi

if docker ps -a --format '{{.Names}}' | grep -qx "$POSTGRES_CONTAINER"; then
  docker start "$POSTGRES_CONTAINER" >/dev/null
  services=(browser-use dashboard "${services[@]:3}")
fi

docker compose up -d "${services[@]}"
