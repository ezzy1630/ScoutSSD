#!/bin/bash
# ============================================================
# ScoutScholar — MLX Server Start Script
# ============================================================
# Starts the local MLX model server on port 8080.
# This runs OUTSIDE Docker on the host machine.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODEL_DIR="${REPO_ROOT}/mlx-models"
MODEL_NAME="mlx-community/phi-4-4bit"
PORT="${MLX_PORT:-8080}"

echo "=== Starting ScoutScholar MLX Server ==="

# Check if model exists
if [ ! -d "${MODEL_DIR}/${MODEL_NAME}" ]; then
    echo "ERROR: Model not found at ${MODEL_DIR}/${MODEL_NAME}"
    echo "Run ./scripts/download-model.sh first."
    exit 1
fi

# Check if already running
if lsof -i :${PORT} >/dev/null 2>&1; then
    echo "WARNING: Port ${PORT} is already in use."
    echo "If mlx_lm.server is already running, you're good."
    echo "Otherwise, kill the process and retry."
    exit 1
fi

echo "Starting mlx_lm.server on port ${PORT}..."
echo "Model: ${MODEL_DIR}/${MODEL_NAME}"
echo "Endpoint: http://localhost:${PORT}/v1/chat/completions"
echo ""
echo "Press Ctrl+C to stop."
echo ""

mlx_lm.server --model "${MODEL_DIR}/${MODEL_NAME}" --port ${PORT}
