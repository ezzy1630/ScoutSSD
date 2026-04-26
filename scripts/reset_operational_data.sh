#!/usr/bin/env bash

set -euo pipefail

DATABASE_URL="${DATABASE_URL:-postgresql://scoutscholar:CHANGE_ME@localhost:5432/scoutscholar}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SESSION_DIR="$ROOT_DIR/docker-data/browser-use/sessions"
PROFILE_DIR="$ROOT_DIR/docker-data/browser-use/profiles"

echo "Resetting operational state only."
echo "Preserved: obsidian-vault profile, essay corpus, and any repo-tracked source materials."

psql "$DATABASE_URL" <<'SQL'
TRUNCATE TABLE
  review_events,
  browser_runs,
  application_fields,
  application_preparations,
  drafts,
  submissions,
  scholarships,
  source_tracking,
  source_connections,
  system_events,
  rate_limits,
  voice_profiles
RESTART IDENTITY CASCADE;
SQL

rm -f "$SESSION_DIR"/*.session 2>/dev/null || true
rm -rf "$PROFILE_DIR"/* 2>/dev/null || true

if curl -fsS http://localhost:8001/health >/dev/null 2>&1; then
  curl -fsS -X POST http://localhost:8001/knowledge/refresh >/dev/null
  echo "Knowledge cache refreshed from Obsidian/profile corpus."
fi

echo "ScoutScholar operational data and local source sessions reset."
