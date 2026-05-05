-- 0013: Drop dead tables, add source alert column, update submission status constraint

DROP TABLE IF EXISTS telegram_notifications;
DROP TABLE IF EXISTS voice_profiles;

ALTER TABLE source_connections ADD COLUMN IF NOT EXISTS last_alert_at TIMESTAMPTZ;

ALTER TABLE submissions DROP CONSTRAINT IF EXISTS submissions_status_check;
ALTER TABLE submissions ADD CONSTRAINT submissions_status_check
  CHECK (status IN ('pending_review', 'submitted', 'failed', 'confirmed', 'unverifiable'));
