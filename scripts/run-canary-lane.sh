#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export MODEL_PROVIDER=modelstudio
export SCOUTSCHOLAR_BUILD_MODE=true
export SCOUTSCHOLAR_SAFE_MODE=true
export SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
export SCOUTSCHOLAR_SUPERVISOR_ENABLED=false
export SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT=false

source_name="${1:?usage: ./scripts/run-canary-lane.sh <source_name>}"

curl -fsS http://localhost:8001/openclaw/status
curl -fsS -X POST http://localhost:8001/openclaw/actions/connect-source \
  -H 'Content-Type: application/json' \
  -d "{\"source\":\"${source_name}\"}"
curl -fsS -X POST http://localhost:8001/openclaw/actions/run-supervisor-tick
