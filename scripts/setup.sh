#!/bin/bash
# ============================================================
# ScoutScholar — Setup Script
# ============================================================
# Checks prerequisites and prepares the environment.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "=== ScoutScholar Setup ==="
echo ""

# Check Docker
if ! command -v docker &>/dev/null; then
    echo "ERROR: Docker is not installed."
    echo "Install Docker Desktop from https://www.docker.com/products/docker-desktop/"
    exit 1
fi

if ! docker info &>/dev/null; then
    echo "ERROR: Docker is not running."
    echo "Start Docker Desktop and try again."
    exit 1
fi
echo "[OK] Docker is running"

# Check Python
if ! command -v python3 &>/dev/null; then
    echo "ERROR: Python 3 is not installed."
    exit 1
fi
echo "[OK] Python 3 found: $(python3 --version)"

# Check Node (for dashboard)
if ! command -v node &>/dev/null; then
    echo "WARNING: Node.js not found. Dashboard won't build without it."
    echo "Install from https://nodejs.org/"
else
    echo "[OK] Node.js found: $(node --version)"
fi

# Check .env
if [ ! -f "${REPO_ROOT}/.env" ]; then
    echo ""
    echo "[ACTION REQUIRED] No .env file found."
    echo "Copy the example and fill in your keys:"
    echo "  cp ${REPO_ROOT}/.env.example ${REPO_ROOT}/.env"
    echo ""
    echo "Required keys (can start with placeholders):"
    echo "  - GOOGLE_API_KEY (from https://aistudio.google.com/apikey)"
    echo "  - OPENROUTER_API_KEY (from https://openrouter.ai/keys)"
    echo "  - OBSIDIAN_API_KEY (from Obsidian Local REST API plugin)"
    echo "  - SCOUTSCHOLAR_OPERATOR_TOKEN (shared secret for dashboard/API control)"
    echo ""
else
    echo "[OK] .env file exists"
fi

# Check Obsidian vault
PROFILE="${REPO_ROOT}/obsidian-vault/00-Profile/profile-summary.md"
if grep -q "_Write 2-3 paragraphs" "${PROFILE}" 2>/dev/null; then
    echo ""
    echo "[ACTION REQUIRED] Profile is using template placeholder."
    echo "Edit ${PROFILE} with your real information."
    echo ""
else
    echo "[OK] Profile has been customized"
fi

# Check MLX model
MODEL_DIR="${REPO_ROOT}/mlx-models"
MODEL_NAME="mlx-community/Phi-4-14B-4bit"
if [ ! -d "${MODEL_DIR}/${MODEL_NAME}" ]; then
    echo ""
    echo "[ACTION REQUIRED] MLX model not downloaded."
    echo "Run: ./scripts/download-model.sh"
    echo ""
else
    echo "[OK] MLX model present"
fi

echo ""
echo "=== Setup complete ==="
echo ""
echo "Next steps:"
echo "  1. cp .env.example .env   (fill in your API keys)"
echo "  2. ./scripts/download-model.sh   (download local AI model)"
echo "  3. docker compose up -d   (start all services)"
echo "  4. ./scripts/start-mlx.sh   (in a separate terminal, start local model)"
echo "  5. Open http://localhost:5678 for n8n"
echo "  6. Open http://localhost:3001 for dashboard"
echo ""
