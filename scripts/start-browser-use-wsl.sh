#!/usr/bin/env bash
# scripts/start-browser-use-wsl.sh
# Starts the browser-use FastAPI service natively in WSL2.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -f "$PROJECT_ROOT/.env" ]; then
  set -a; source "$PROJECT_ROOT/.env"; set +a
fi

export DATABASE_URL="${DATABASE_URL:-postgresql://scoutscholar:scoutscholar_dev_change_me@localhost:5432/scoutscholar}"
export BROWSER_USE_HEADLESS="${BROWSER_USE_HEADLESS:-false}"
export SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT="${SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT:-true}"

BROWSER_USE_DIR="$PROJECT_ROOT/browser-use"

if ! python3 -c "import playwright" 2>/dev/null; then
  echo "Installing Playwright browsers..."
  cd "$BROWSER_USE_DIR" && pip install playwright && playwright install chromium
fi

echo "Starting browser-use on port 8000..."
cd "$BROWSER_USE_DIR"
exec python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
