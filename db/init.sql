-- ============================================================
-- ScoutScholar v3.0 — PostgreSQL Schema
-- ============================================================
-- Run on first boot. Safe to re-run (IF NOT EXISTS guards).

-- UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ─── Scholarships ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS scholarships (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    fingerprint TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    source TEXT NOT NULL,
    source_url TEXT,
    listing_url TEXT,
    detail_url TEXT,
    application_url TEXT,
    verified_live_url TEXT,
    url_status TEXT DEFAULT 'unknown',
    url_http_status INTEGER,
    url_last_checked_at TIMESTAMPTZ,
    url_error TEXT,
    amount NUMERIC,
    deadline DATE,
    description TEXT,
    eligibility TEXT,
    essay_prompt TEXT,
    word_limit INTEGER,
    category TEXT DEFAULT 'general',
    status TEXT NOT NULL DEFAULT 'discovered'
        CHECK (status IN ('discovered','scored','drafting','draft_ready','submitted','awarded','rejected','expired')),
    score NUMERIC,
    score_reasons JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_scholarships_status ON scholarships(status);
CREATE INDEX IF NOT EXISTS idx_scholarships_deadline ON scholarships(deadline);
CREATE INDEX IF NOT EXISTS idx_scholarships_fingerprint ON scholarships(fingerprint);
CREATE INDEX IF NOT EXISTS idx_scholarships_source ON scholarships(source);

-- ─── Source Tracking ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS source_tracking (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source_name TEXT NOT NULL,
    last_scraped_at TIMESTAMPTZ,
    items_found INTEGER DEFAULT 0,
    new_items INTEGER DEFAULT 0,
    status TEXT DEFAULT 'ok' CHECK (status IN ('ok','error','disabled')),
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_source_tracking_name ON source_tracking(source_name);

-- ─── Source Connections ────────────────────────────────────
CREATE TABLE IF NOT EXISTS source_connections (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source_name TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'never_connected'
        CHECK (status IN ('never_connected','connecting','connected','reauth_required','expired','failed')),
    session_path TEXT,
    connected_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,
    last_verified_at TIMESTAMPTZ,
    last_error TEXT,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_source_connections_status ON source_connections(status);

-- ─── Drafts ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS drafts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    scholarship_id UUID REFERENCES scholarships(id) ON DELETE CASCADE,
    version INTEGER DEFAULT 1,
    content TEXT,
    word_count INTEGER,
    voice_profile_version TEXT,
    humanized BOOLEAN DEFAULT false,
    model_used TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_drafts_scholarship ON drafts(scholarship_id);

-- ─── Submissions ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS submissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    scholarship_id UUID REFERENCES scholarships(id) ON DELETE CASCADE,
    draft_id UUID REFERENCES drafts(id),
    submitted_at TIMESTAMPTZ DEFAULT NOW(),
    submission_method TEXT DEFAULT 'browser_use',
    submission_url TEXT,
    screenshot_path TEXT,
    status TEXT DEFAULT 'submitted' CHECK (status IN ('submitted','confirmed','failed','pending_review')),
    error_message TEXT,
    metadata JSONB
);

CREATE INDEX IF NOT EXISTS idx_submissions_scholarship ON submissions(scholarship_id);
CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(status);

-- ─── Submission Audit Logs ─────────────────────────────────
CREATE TABLE IF NOT EXISTS submission_audit_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    scholarship_id UUID NOT NULL REFERENCES scholarships(id) ON DELETE CASCADE,
    preparation_id UUID REFERENCES application_preparations(id) ON DELETE SET NULL,
    field_provenance JSONB DEFAULT '[]'::jsonb,
    inferred_fields JSONB DEFAULT '[]'::jsonb,
    uploaded_documents JSONB DEFAULT '[]'::jsonb,
    final_url TEXT,
    screenshot_path TEXT,
    submitted_at TIMESTAMPTZ DEFAULT NOW(),
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_submission_audit_scholarship ON submission_audit_logs(scholarship_id);
ALTER TABLE submission_audit_logs ADD COLUMN IF NOT EXISTS preparation_id UUID REFERENCES application_preparations(id) ON DELETE SET NULL;
ALTER TABLE submission_audit_logs ADD COLUMN IF NOT EXISTS field_provenance JSONB DEFAULT '[]'::jsonb;
ALTER TABLE submission_audit_logs ADD COLUMN IF NOT EXISTS inferred_fields JSONB DEFAULT '[]'::jsonb;
ALTER TABLE submission_audit_logs ADD COLUMN IF NOT EXISTS uploaded_documents JSONB DEFAULT '[]'::jsonb;
ALTER TABLE submission_audit_logs ADD COLUMN IF NOT EXISTS final_url TEXT;
ALTER TABLE submission_audit_logs ADD COLUMN IF NOT EXISTS screenshot_path TEXT;
ALTER TABLE submission_audit_logs ADD COLUMN IF NOT EXISTS submitted_at TIMESTAMPTZ DEFAULT NOW();
ALTER TABLE submission_audit_logs ADD COLUMN IF NOT EXISTS metadata JSONB DEFAULT '{}'::jsonb;

-- ─── Rate Limiting ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS rate_limits (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    platform TEXT NOT NULL,
    submission_date DATE DEFAULT CURRENT_DATE,
    count INTEGER DEFAULT 1,
    UNIQUE(platform, submission_date)
);

-- ─── Voice Profile ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS voice_profiles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    version INTEGER DEFAULT 1,
    profile_data JSONB NOT NULL,
    essay_count INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ─── Fact Ledger ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS fact_ledger (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    key TEXT UNIQUE NOT NULL,
    value_text TEXT,
    value_json JSONB,
    category TEXT NOT NULL,
    source_path TEXT NOT NULL,
    source_reference TEXT NOT NULL,
    confidence NUMERIC DEFAULT 1.0,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fact_ledger_category ON fact_ledger(category);

-- ─── Answer Bank ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS answer_bank_entries (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    theme TEXT NOT NULL,
    source_path TEXT NOT NULL,
    story_summary TEXT,
    story_beats JSONB DEFAULT '[]'::jsonb,
    outcome TEXT,
    facts_used JSONB DEFAULT '[]'::jsonb,
    style_notes JSONB DEFAULT '[]'::jsonb,
    excerpt TEXT NOT NULL,
    tags JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_answer_bank_theme ON answer_bank_entries(theme);

-- ─── Application Preparations ───────────────────────────────
CREATE TABLE IF NOT EXISTS application_preparations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    scholarship_id UUID NOT NULL REFERENCES scholarships(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'new'
        CHECK (status IN ('new','needs_qualification','qualified','preparing_fields','preparing_essay','research_ready','blocked_action_needed','ready_for_review','approved_to_submit','queued_for_submission','submitted','submission_failed','failed','expired')),
    tier TEXT,
    priority_score NUMERIC DEFAULT 0,
    needs_review BOOLEAN DEFAULT false,
    blocker_reason TEXT,
    platform_step TEXT,
    review_reached_at TIMESTAMPTZ,
    confirmation_reached_at TIMESTAMPTZ,
    qualification_data JSONB DEFAULT '{}'::jsonb,
    review_summary JSONB DEFAULT '{}'::jsonb,
    current_url TEXT,
    screenshot_paths JSONB DEFAULT '[]'::jsonb,
    last_action TEXT,
    essay_status TEXT DEFAULT 'not_needed',
    essay_draft_id UUID REFERENCES drafts(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(scholarship_id)
);

CREATE INDEX IF NOT EXISTS idx_preparations_status ON application_preparations(status);
CREATE INDEX IF NOT EXISTS idx_preparations_priority ON application_preparations(priority_score DESC);

ALTER TABLE scholarships ADD COLUMN IF NOT EXISTS listing_url TEXT;
ALTER TABLE scholarships ADD COLUMN IF NOT EXISTS detail_url TEXT;
ALTER TABLE scholarships ADD COLUMN IF NOT EXISTS application_url TEXT;
ALTER TABLE scholarships ADD COLUMN IF NOT EXISTS verified_live_url TEXT;
ALTER TABLE scholarships ADD COLUMN IF NOT EXISTS url_status TEXT DEFAULT 'unknown';
ALTER TABLE scholarships ADD COLUMN IF NOT EXISTS url_http_status INTEGER;
ALTER TABLE scholarships ADD COLUMN IF NOT EXISTS url_last_checked_at TIMESTAMPTZ;
ALTER TABLE scholarships ADD COLUMN IF NOT EXISTS url_error TEXT;
CREATE INDEX IF NOT EXISTS idx_scholarships_url_status ON scholarships(url_status);

UPDATE scholarships
SET listing_url = COALESCE(listing_url, source_url),
    application_url = COALESCE(application_url, source_url)
WHERE listing_url IS NULL OR application_url IS NULL;

ALTER TABLE answer_bank_entries ADD COLUMN IF NOT EXISTS story_summary TEXT;
ALTER TABLE answer_bank_entries ADD COLUMN IF NOT EXISTS story_beats JSONB DEFAULT '[]'::jsonb;
ALTER TABLE answer_bank_entries ADD COLUMN IF NOT EXISTS outcome TEXT;
ALTER TABLE answer_bank_entries ADD COLUMN IF NOT EXISTS facts_used JSONB DEFAULT '[]'::jsonb;
ALTER TABLE answer_bank_entries ADD COLUMN IF NOT EXISTS style_notes JSONB DEFAULT '[]'::jsonb;

ALTER TABLE application_preparations DROP CONSTRAINT IF EXISTS application_preparations_status_check;
ALTER TABLE application_preparations
ADD CONSTRAINT application_preparations_status_check
CHECK (status IN ('new','needs_qualification','qualified','preparing_fields','preparing_essay','research_ready','blocked_action_needed','ready_for_review','approved_to_submit','queued_for_submission','submitted','submission_failed','failed','expired'));
ALTER TABLE application_preparations ADD COLUMN IF NOT EXISTS platform_step TEXT;
ALTER TABLE application_preparations ADD COLUMN IF NOT EXISTS review_reached_at TIMESTAMPTZ;
ALTER TABLE application_preparations ADD COLUMN IF NOT EXISTS confirmation_reached_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS idx_preparations_platform_step ON application_preparations(platform_step);

-- ─── Application Fields ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS application_fields (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    preparation_id UUID NOT NULL REFERENCES application_preparations(id) ON DELETE CASCADE,
    field_name TEXT NOT NULL,
    label TEXT,
    value_text TEXT,
    source_type TEXT NOT NULL,
    source_reference TEXT,
    confidence NUMERIC DEFAULT 1.0,
    needs_review BOOLEAN DEFAULT false,
    required BOOLEAN DEFAULT false,
    missing_reason TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(preparation_id, field_name)
);

CREATE INDEX IF NOT EXISTS idx_application_fields_preparation ON application_fields(preparation_id);

-- ─── Browser Runs ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS browser_runs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    preparation_id UUID REFERENCES application_preparations(id) ON DELETE CASCADE,
    scholarship_id UUID REFERENCES scholarships(id) ON DELETE CASCADE,
    source_name TEXT,
    phase TEXT,
    current_url TEXT,
    details JSONB DEFAULT '{}'::jsonb,
    source TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','running','blocked','completed','failed')),
    last_url TEXT,
    last_action TEXT,
    screenshot_path TEXT,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_browser_runs_preparation ON browser_runs(preparation_id);
ALTER TABLE browser_runs ADD COLUMN IF NOT EXISTS scholarship_id UUID REFERENCES scholarships(id) ON DELETE CASCADE;
ALTER TABLE browser_runs ADD COLUMN IF NOT EXISTS source_name TEXT;
ALTER TABLE browser_runs ADD COLUMN IF NOT EXISTS phase TEXT;
ALTER TABLE browser_runs ADD COLUMN IF NOT EXISTS current_url TEXT;
ALTER TABLE browser_runs ADD COLUMN IF NOT EXISTS details JSONB DEFAULT '{}'::jsonb;
CREATE INDEX IF NOT EXISTS idx_browser_runs_scholarship ON browser_runs(scholarship_id);

-- ─── Review Events ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS review_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    preparation_id UUID NOT NULL REFERENCES application_preparations(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'user',
    comment TEXT,
    payload JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_review_events_preparation ON review_events(preparation_id);

-- ─── System Events ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS system_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_type TEXT NOT NULL,
    message TEXT NOT NULL,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_system_events_created_at ON system_events(created_at DESC);

-- ─── Updated_at trigger ─────────────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_scholarships_updated ON scholarships;
CREATE TRIGGER trg_scholarships_updated
    BEFORE UPDATE ON scholarships
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

DROP TRIGGER IF EXISTS trg_preparations_updated ON application_preparations;
CREATE TRIGGER trg_preparations_updated
    BEFORE UPDATE ON application_preparations
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ─── v3.1 Schema Additions ──────────────────────────────────

-- Submission confirmation tracking (items 3 & 8)
ALTER TABLE submissions ADD COLUMN IF NOT EXISTS confirmation_url TEXT;
ALTER TABLE submissions ADD COLUMN IF NOT EXISTS confirmation_reference TEXT;
ALTER TABLE submissions ADD COLUMN IF NOT EXISTS submitted_at TIMESTAMPTZ DEFAULT NOW();

-- Dynamic field discovery + retry tracking (items 4 & 5)
ALTER TABLE application_preparations ADD COLUMN IF NOT EXISTS discovered_fields JSONB;
ALTER TABLE application_preparations ADD COLUMN IF NOT EXISTS retry_count INTEGER DEFAULT 0;
ALTER TABLE application_preparations ADD COLUMN IF NOT EXISTS last_retry_at TIMESTAMPTZ;
ALTER TABLE application_preparations ADD COLUMN IF NOT EXISTS auto_resolved_at TIMESTAMPTZ;

-- Essay rating log (item 9) — stored as system_events with event_type='essay_rating'
-- No new table needed; metadata JSONB carries scholarship_id, draft_id, rating, comment

-- Scholarship source success tracking index (item 7)
CREATE INDEX IF NOT EXISTS idx_submissions_status_source
    ON submissions(status);
CREATE INDEX IF NOT EXISTS idx_submissions_url ON submissions(submission_url);

-- DEPRECATED: telegram_notifications table — retained for data migration only.
-- New notifications use Discord. This table can be dropped after migration.
-- Telegram notification tracking (item 6)
CREATE TABLE IF NOT EXISTS telegram_notifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    preparation_id UUID NOT NULL REFERENCES application_preparations(id) ON DELETE CASCADE,
    message_id TEXT,
    chat_id TEXT,
    sent_at TIMESTAMPTZ DEFAULT NOW(),
    status TEXT DEFAULT 'sent' CHECK (status IN ('sent', 'failed', 'approved', 'denied')),
    response_at TIMESTAMPTZ,
    response_actor TEXT,
    metadata JSONB DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_telegram_notifications_prep
    ON telegram_notifications(preparation_id);
CREATE INDEX IF NOT EXISTS idx_telegram_notifications_status
    ON telegram_notifications(status);

-- Allow 'approved' and 'denied' response states on telegram_notifications
ALTER TABLE telegram_notifications
    DROP CONSTRAINT IF EXISTS telegram_notifications_status_check;
ALTER TABLE telegram_notifications
    ADD CONSTRAINT telegram_notifications_status_check
    CHECK (status IN ('sent', 'failed', 'approved', 'denied'));

-- ─── Recommenders ───────────────────────────────────────────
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

DROP TRIGGER IF EXISTS trg_recommenders_updated ON recommenders;
CREATE TRIGGER trg_recommenders_updated
    BEFORE UPDATE ON recommenders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
