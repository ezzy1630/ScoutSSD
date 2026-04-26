# ScoutScholar Autonomy Cutover Verification

Date: 2026-03-27

## Goal

Prove that the autonomy cutover no longer treats generic scholarship listing pages as real application targets, preserves human review, and separates batch-approvable items from individual-review items.

## Backend verification

Run:

```bash
cd /Volumes/Neural/ScoutSSD/browser-use
/Volumes/Neural/ScoutSSD/.venv/bin/python -m pytest -q
```

Expected:

- all backend tests pass
- listing pages are classified as `listing` or `detail`, not `verified`
- submit URL resolution refuses unverified targets
- source-specific auth gating does not pause unrelated public work
- manual field merges preserve `human_verified` and `human_override` values

## Dashboard verification

Run:

```bash
cd /Volumes/Neural/ScoutSSD/dashboard
npm test
npm run build
```

Expected:

- dashboard tests pass
- production build succeeds
- overview mapping exposes `batchQueue` and individual review queue

## Live database sanity checks

Before relaunch, inspect old data:

```bash
psql "${DATABASE_URL:-postgresql://scoutscholar:CHANGE_ME@localhost:5432/scoutscholar}" -c "SELECT source, title, url_status, verified_live_url FROM scholarships WHERE source IN ('scholarships360','fastweb') ORDER BY updated_at DESC NULLS LAST LIMIT 20;"
```

Expected before reset:

- historical rows may still show stale `verified` values from the pre-cutover system

Expected after reset and fresh rediscovery:

- generic category pages are no longer marked `verified`
- `verified_live_url` is null unless the system found a real application target

## Relaunch order

1. Keep automation paused while tests and build verification run.
2. Reset operational data:

```bash
/Volumes/Neural/ScoutSSD/scripts/reset_operational_data.sh
```

3. Start Postgres if needed.
4. Start browser-use.
5. Start dashboard.
6. Start `n8n` after browser-use and dashboard are confirmed healthy.

## Manual UI checks after relaunch

1. Trigger a supervisor tick.
2. Confirm a login-blocked source does not stop public-source discovery.
3. Confirm a no-essay verified item appears in the batch lane.
4. Confirm an essay-bearing verified item appears in the individual review lane.
5. Confirm the preparation detail shows one primary verified application link, not multiple competing submit links.
6. Confirm editing a field in the dashboard persists across a refresh/tick.
