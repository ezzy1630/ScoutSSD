#!/bin/bash
# ============================================================
# ScoutScholar — MLX Model Download Script
# ============================================================
# Downloads the recommended MLX model to the local mlx-models/ directory.
# Run this once before starting the MLX server.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODEL_DIR="${REPO_ROOT}/mlx-models"
MODEL_NAME="mlx-community/phi-4-4bit"

echo "=== ScoutScholar MLX Model Setup ==="
echo ""
echo "Model: ${MODEL_NAME}"
echo "Target: ${MODEL_DIR}/"
echo ""

# Check if mlx-lm is installed
if ! python3 -c "import mlx_lm" 2>/dev/null; then
    echo "Installing mlx-lm..."
    pip3 install mlx-lm --break-system-packages
fi

# Create model directory
mkdir -p "${MODEL_DIR}"

# Check if model already exists
if [ -d "${MODEL_DIR}/${MODEL_NAME}" ]; then
    echo "Model already exists at ${MODEL_DIR}/${MODEL_NAME}"
    echo "Delete the directory and re-run to re-download."
    exit 0
fi

echo "Downloading model (this may take several minutes)..."
echo "The model is ~8GB. Ensure you have sufficient disk space."
echo ""

python3 -c "
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id='${MODEL_NAME}',
    local_dir='${MODEL_DIR}/${MODEL_NAME}',
)
print('Download complete!')
"

echo ""
echo "=== Model downloaded to ${MODEL_DIR}/${MODEL_NAME} ==="
echo ""
echo "To start the MLX server:"
echo "  mlx_lm.server --model ${MODEL_DIR}/${MODEL_NAME} --port 8080"
echo ""
echo "Or use the start script:"
echo "  ./scripts/start-mlx.sh"
