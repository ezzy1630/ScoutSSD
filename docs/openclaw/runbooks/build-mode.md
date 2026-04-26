# Build Mode Runbook

Build mode keeps OpenClaw orchestration bounded while the pipeline is still being validated.

## Expected settings

- `SCOUTSCHOLAR_BUILD_MODE=true`
- `SCOUTSCHOLAR_SAFE_MODE=true`
- `SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false`
- `SCOUTSCHOLAR_SUPERVISOR_ENABLED=false`
- `SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT=false`

## Allowed OpenClaw actions

- `GET /openclaw/status`
- `POST /openclaw/actions/run-supervisor-tick`
- `POST /openclaw/actions/refresh-knowledge`
- `POST /openclaw/actions/connect-source`

## Approved Mac canary lane

- One source only per canary run.
- One authenticated item only; stop after the bounded lane reaches `review_step` or `submitted_confirmation`.
- Final submit stays disabled throughout the canary.
- Audit evidence and browser-run evidence are required before treating the run as successful.

## Exit criteria

- One authenticated application lane reaches review or confirmation reliably.
- `browser_runs` evidence is non-zero after the canary.
- At least one preparation reaches `review_step` or `submitted_confirmation`.
- Submission audit logs are present if confirmation is reached.
- Manual operator review signs off on enabling live mode.

## Evidence check

- Run `bash scripts/check-canary-artifacts.sh` after the canary.
- Success requires non-zero `browser_runs`.
- Success requires at least one `review_step` or `submitted_confirmation` preparation.
- Success requires submission audit evidence if the lane reached confirmation.
