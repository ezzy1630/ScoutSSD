#!/usr/bin/env bash
set -euo pipefail

echo "Checking Docker..."
docker --version
docker compose version

echo "Checking WSL env..."
test -n "${MODELSTUDIO_API_KEY:-}"
test -n "${SCOUTSCHOLAR_SESSION_KEY:-}"

echo "Checking build-mode scripts..."
test -x scripts/start-build-mode.sh
test -x scripts/start-live-mode.sh
