#!/usr/bin/env bash
# =============================================================
# ScoutScholar — Upgrade Pass Deploy Script
# Run this on the Linux host after pulling the latest files.
# =============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_ROOT"

echo "=== ScoutScholar Upgrade Deploy ==="
echo ""

# ── 1. Apply DB migration ─────────────────────────────────────
# Extract only the new DDL lines from init.sql (idempotent — all use IF NOT EXISTS).
# Safe to re-run; existing tables/indexes are untouched.
echo "[1/4] Applying DB migration (recommenders table + notification constraint)..."

docker compose exec -T postgres psql \
  -U "${POSTGRES_USER:-scoutscholar}" \
  -d "${POSTGRES_DB:-scoutscholar}" << 'SQL'
-- Drop old status constraint (if it didn't include 'approved'/'denied')
ALTER TABLE telegram_notifications
    DROP CONSTRAINT IF EXISTS telegram_notifications_status_check;
ALTER TABLE telegram_notifications
    ADD CONSTRAINT telegram_notifications_status_check
    CHECK (status IN ('sent', 'failed', 'approved', 'denied'));

-- Recommenders table
CREATE TABLE IF NOT EXISTS recommenders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    scholarship_id UUID NOT NULL REFERENCES scholarships(id) ON DELETE CASCADE,
    preparation_id UUID REFERENCES application_preparations(id) ON DELETE SET NULL,
    recommender_email TEXT,
    recommender_name TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'sent', 'confirmed', 'declined')),
    draft_email_text TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(scholarship_id)
);
CREATE INDEX IF NOT EXISTS idx_recommenders_scholarship ON recommenders(scholarship_id);
CREATE INDEX IF NOT EXISTS idx_recommenders_status ON recommenders(status);

SELECT 'Migration complete.' AS result;
SQL

echo "[OK] Migration applied."
echo ""

# ── 2. Rebuild browser-use and telegram-poller images ─────────
echo "[2/4] Rebuilding browser-use and telegram-poller images..."
docker compose build browser-use telegram-poller
echo "[OK] Images built."
echo ""

# ── 3. Restart browser-use (rolling update) ──────────────────
echo "[3/4] Restarting browser-use service..."
docker compose up -d --force-recreate browser-use
echo "[OK] browser-use restarted."
echo ""

# ── 4. Start telegram-poller (new service) ────────────────────
echo "[4/4] Starting telegram-poller service..."
docker compose up -d telegram-poller
echo "[OK] telegram-poller started."
echo ""

# ── Health check ──────────────────────────────────────────────
sleep 4
echo "=== Health Check ==="
echo ""

if curl -sf http://localhost:8001/health > /dev/null 2>&1; then
    echo "[OK] Browser-Use API: http://localhost:8001"
else
    echo "[WARN] Browser-Use API not yet responding (may still be starting)"
fi

if curl -sf http://localhost:8001/ops/reconcile -X POST > /dev/null 2>&1; then
    echo "[OK] Reconcile endpoint: responding"
else
    echo "[WARN] /ops/reconcile not yet responding"
fi

POLLER_STATUS=$(docker compose ps telegram-poller --format "{{.Status}}" 2>/dev/null || echo "unknown")
echo "[INFO] telegram-poller status: ${POLLER_STATUS}"

echo ""
echo "=== Deploy Complete ==="
echo ""
echo "New endpoints available:"
echo "  POST http://localhost:8001/ops/delivery/callback  — secure approve/deny via webhook"
echo "  POST http://localhost:8001/ops/reconcile          — fix approval-submission gap"
echo "  GET  http://localhost:8001/sources/health         — session freshness check"
echo "  GET  http://localhost:8001/recommenders           — pending recommendation letters"
echo ""
echo "Telegram bot is polling. Send /status to your bot to verify."
echo ""
echo "To view poller logs:"
echo "  docker compose logs -f telegram-poller"
echo ""
