#!/usr/bin/env bash
set -euo pipefail

curl -fsS http://localhost:8001/openclaw/status
curl -fsS -X POST http://localhost:8001/openclaw/actions/refresh-knowledge
