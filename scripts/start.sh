#!/bin/bash
# ============================================================
# ScoutScholar — Start All Services
# ============================================================
# Starts Docker services and (optionally) the MLX server.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "=== Starting ScoutScholar ==="
echo ""

# Start Docker services
echo "Starting Docker services..."
cd "${REPO_ROOT}"
docker compose up -d

echo ""
echo "Waiting for services to be healthy..."
sleep 5

# Check health
if curl -s http://localhost:5678/healthz >/dev/null 2>&1; then
    echo "[OK] n8n is running at http://localhost:5678"
else
    echo "[WAIT] n8n is starting up (may take 30s)..."
fi

if curl -s http://localhost:8001/health >/dev/null 2>&1; then
    echo "[OK] Browser-Use service is running at http://localhost:8001"
else
    echo "[WAIT] Browser-Use service is starting..."
fi

echo ""
echo "=== Services Started ==="
echo ""
echo "  n8n:        http://localhost:5678"
echo "  Dashboard:  http://localhost:3001"
echo "  Browser-Use: http://localhost:8001"
echo ""
echo "To start the local MLX model server:"
echo "  ./scripts/start-mlx.sh   (run in a separate terminal)"
echo ""
echo "To view logs:"
echo "  docker compose logs -f"
echo ""
