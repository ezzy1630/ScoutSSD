# ScoutSSD Open-Source Readiness Design

**Date:** 2026-05-04
**Status:** Approved
**Approach:** Surgical Hardening (Approach A)

## Goal

Prepare ScoutSSD for public GitHub release while keeping the local system fully functional. Remove all secrets, PII, and hardcoded personal data from both the git history and the working tree, but preserve real data locally via `.gitignore` and template files.

---

## Section 1: Git History Scrubbing

### Problem

The `.env` file was never committed (confirmed via `git log --all --full-history -- .env`). However, several sensitive values exist in the git history across 40+ commits.

### Secrets/PII in Git History

| Pattern | Occurrences | Files Affected | Severity |
|---|---|---|---|
| `ORIGINAL_DB_PASSWORD` (DB password) | ~9 | db.py, db.ts, ensure_schema.py, scripts, planning docs | CRITICAL |
| `Your Name` / `your.email@example.com` / `your-username` | 41 | test_application_prep.py, test_main.py, test_submitter.py, profile-summary.md | HIGH |
| Discord channel IDs (4 channels) | 14 | discord_client.py, planning docs/specs | MEDIUM |
| `/home/YOUR_USERNAME/` paths | 32 | planning docs, commit instructions in specs | LOW |

### Not in Git History (Safe)

- Real API keys (Gemini `AIza...`, OpenRouter `sk-or-...`, Obsidian `79xx...`)
- n8n encryption key (`REDACTED_N8N_KEY...`)
- Real callback secret hash (`REDACTED_CALLBACK_HASH...`)
- Phone number, DOB, home address
- `.env` file (never committed, only `.env.example` with placeholders)

### Scrub Plan

Use `git-filter-repo` with a blob callback that replaces:

| Original | Replacement |
|---|---|
| `ORIGINAL_DB_PASSWORD` | `CHANGE_ME` |
| `Your Name` | `Your Name` |
| `your.email@example.com` | `your.email@example.com` |
| `your-username` | `your-username` |
| `DISCORD_CHANNEL_ID` | `DISCORD_CHANNEL_ID` |
| `DISCORD_REVIEW_CHANNEL_ID` | `DISCORD_REVIEW_CHANNEL_ID` |
| `DISCORD_LOG_CHANNEL_ID` | `DISCORD_LOG_CHANNEL_ID` |
| `DISCORD_HISTORY_CHANNEL_ID` | `DISCORD_HISTORY_CHANNEL_ID` |
| `/home/YOUR_USERNAME` | `/home/YOUR_USERNAME` |

### Verification

After scrubbing, run these commands to confirm zero hits:
- `git log --all -p -S "ORIGINAL_DB_PASSWORD"`
- `git log --all -p -S "Your Name"`
- `git log --all -p -S "DISCORD_CHANNEL_ID_PREFIX"`
- `git log --all -p -S "/home/YOUR_USERNAME"`

### Post-Scrub

All commit SHAs will change (expected — never pushed to remote). Local system continues working since working tree files are unchanged.

---

## Section 2: .gitignore Hardening + Template Files

### New .gitignore Entries

```
# Personal data (real files kept locally, templates committed)
obsidian-vault/00-Profile/profile-summary.md
obsidian-vault/01-Essays/
obsidian-vault/03-VoiceProfile/voice-profile.json
obsidian-vault/04-System/api-usage.md
obsidian-vault/04-System/daily-log.md

# Test/build artifacts
browser-use/test_output.txt

# Obsidian plugin bundles (install via Obsidian, not git)
obsidian-vault/.obsidian/plugins/

# Application data directory
data/

# Browser session files
*.session
sessions/

# Temporary fix scripts (outer level)
tmp_fix*.py
```

### Template Files to Create

| Template File | Description |
|---|---|
| `obsidian-vault/00-Profile/profile-template.md` | Shows the profile structure with placeholder data |
| `obsidian-vault/01-Essays/essay-template.md` | Shows expected essay format with placeholder |
| `obsidian-vault/03-VoiceProfile/voice-profile-template.json` | Shows the voice profile JSON schema with placeholder |

Users copy templates to the real filenames and fill in their own data. The real files are gitignored.

---

## Section 3: Source Code Hardening

### Files Requiring Changes

| File | Issue | Fix |
|---|---|---|
| `scripts/reset_operational_data.sh` | Hardcoded password in DATABASE_URL fallback | `DATABASE_URL="${DATABASE_URL:?DATABASE_URL must be set}"` |
| `dashboard/src/lib/db.ts` | Fallback connection string with password | Remove fallback, require DATABASE_URL env var |
| `db/ensure_schema.py` | Fallback DATABASE_URL with password | Remove fallback, raise if not set |
| `scripts/check-canary-artifacts.sh` | Fallback with password | Remove fallback |
| `browser-use/discord_client.py` | Default Discord channel IDs hardcoded | Use env vars only, no hardcoded defaults |
| `browser-use/tests/test_application_prep.py` | "Your Name" and email in test data | Replace with "Jane Doe" / "jane@example.com" |
| `browser-use/tests/test_main.py` | Same | Replace with generic test data |
| `browser-use/tests/test_submitter.py` | Same | Replace with generic test data |
| `browser-use/profile_loader.py` | Default profile path | Already uses env var; update default to template path |

### Principle

No file in the repo should contain real credentials, personal data, or user-specific paths. All such values come from environment variables with no hardcoded fallbacks (or safe placeholder fallbacks only).

---

## Section 4: Outer-Level File Consolidation

### Files to Merge into Inner Repo

| Outer File | Destination | Changes |
|---|---|---|
| `infra/scoutscholar-api.service` | `infra/systemd/` | Replace `/home/YOUR_USERNAME/` with `%h` or `$HOME` |
| `infra/scoutscholar-discord.service` | `infra/systemd/` | Same |
| `infra/scoutscholar-dashboard.service` | `infra/systemd/` | Same |
| `infra/wsl_keepalive.bat` | `infra/windows/` | No changes needed |
| `infra/keep_wsl_alive.vbs` | `infra/windows/` | No changes needed |
| `scripts/populate_profile_fields.py` | `scripts/` | Remove hardcoded name/email defaults, use env vars |
| `db/migrations/0013_...sql` | `db/migrations/` | No changes needed |

### Files to Discard

| Outer File | Reason |
|---|---|
| `tmp_fix.py`, `tmp_fix2.py`, `tmp_fix3.py` | Temporary scripts with secrets/PII, no ongoing value |
| `scripts/start.sh` (outer) | Duplicate of inner `scripts/start-all.sh`, has hardcoded paths |
| `scripts/run_browser_use_api.sh` (outer) | Duplicate, has hardcoded `/home/YOUR_USERNAME/` paths |
| `ops/inventory/off_repo_artifacts.md` | Internal tracking, not useful publicly |
| `scripts/cleanup_drafts.sql` | One-off utility |
| `scripts/reset_essays.sql` | One-off utility |

### Docs Handling

| Outer File | Verdict | Reason |
|---|---|---|
| `docs/superpowers/specs/2026-04-25-essay-quality-anti-ai-detection-design.md` | **Exclude** | Contains "ORIGINAL_USERNAME's voice markers" (2 occurrences) and describes anti-AI-detection design with ethical/reputational concerns for public release |
| `ops/inventory/off_repo_artifacts.md` | **Exclude** | Contains `C:\Users\YOUR_USERNAME\` paths revealing local username; internal ops document with zero public value |

No other outer docs files were found. The inner repo's `docs/` directory will be audited during implementation for any remaining sensitive references (the planning docs in `docs/superpowers/plans/` were already identified in Section 1 as containing Discord IDs and `/home/YOUR_USERNAME/` paths — these will be scrubbed via git-filter-repo).

---

## Section 5: Public-Facing Documentation

### Files to Create

| File | Content |
|---|---|
| `README.md` | Project overview, architecture, features, screenshots, setup instructions, license badge |
| `CONTRIBUTING.md` | Contribution guidelines, dev setup, PR process, code style |
| `LICENSE` | MIT License (2026, Your Name) |
| `SECURITY.md` | Vulnerability reporting instructions |

### Files to Update

| File | Changes |
|---|---|
| `.env.example` | Add comments for all vars, ensure complete, reference SECURITY.md |
| `QUICKSTART.md` | Remove personal paths/config references, make generic |

---

## Section 6: Preventive Security

### Measures

| Measure | Description |
|---|---|
| Pre-commit hook (gitleaks) | Scan staged files for secret patterns before allowing commits |
| `.gitattributes` | Normalize line endings to LF, prevent cross-platform issues |
| GitHub secret scanning | Enable (free for public repos) |
| GitHub branch protection | Require PR reviews on `main` |
| SECURITY.md | Instructions for responsible disclosure |

### Pre-commit Hook Setup

Install `gitleaks` and add to `.pre-commit-config.yaml` or as a standalone git hook. This prevents future accidental commits of secrets.

---

## Execution Order

1. Git history scrubbing (Section 1) — do first since it rewrites SHAs
2. Source code hardening (Section 3) — fix working tree files
3. .gitignore hardening + templates (Section 2) — protect local data
4. Outer-level consolidation (Section 4) — merge useful files
5. Public-facing docs (Section 5) — README, LICENSE, etc.
6. Preventive security (Section 6) — hooks, .gitattributes
7. Final verification — scan entire repo for remaining secrets/PII
8. Create GitHub repo and push

---

## Success Criteria

- Zero secrets/PII in git history (verified via `git log -p -S` scans)
- Zero secrets/PII in working tree tracked files
- Local system still runs with real `.env` and personal data files
- `.env.example` has all required vars documented
- README, LICENSE, CONTRIBUTING, SECURITY files exist
- Pre-commit hook blocks future secret commits
- All tests pass after changes
