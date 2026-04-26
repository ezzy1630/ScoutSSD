#!/usr/bin/env bash
set -euo pipefail

psql "${DATABASE_URL:-postgresql://scoutscholar:CHANGE_ME@localhost:5432/scoutscholar}" -Atc "
select 'browser_runs=' || count(*) from browser_runs
union all
select 'submission_audit_logs=' || count(*) from submission_audit_logs
union all
select 'review_step_preparations=' || count(*) from application_preparations where platform_step = 'review_step'
union all
select 'submitted_confirmation_preparations=' || count(*) from application_preparations where platform_step = 'submitted_confirmation';
"
