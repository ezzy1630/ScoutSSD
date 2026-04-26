# Windows Later Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Execute the actual ScoutScholar migration on the Windows machine after the Mac staging work is complete.

**Architecture:** Use the Windows box as the first OpenClaw host in WSL2, keep ScoutScholar in build mode, validate provider auth and the OpenClaw bridge, then run one real Windows canary before enabling any broader automation.

**Tech Stack:** Windows 11, WSL2 Ubuntu, Docker, FastAPI, PostgreSQL, OpenClaw, Alibaba Model Studio

---

### Task 1: Bring Up The Windows Build Environment

**Files:**
- Use: `docs/openclaw/windows-env-template.md`
- Use: `docs/openclaw/windows-wsl2-setup.md`
- Use: `scripts/windows-preflight.sh`
- Use: `scripts/start-build-mode.sh`

- [ ] **Step 1: Copy the env template into the real Windows WSL2 environment**

```bash
cp docs/openclaw/windows-env-template.md /tmp/windows-env-template-preview.md
```

On Windows/WSL2, translate the template values into the real `.env` or OpenClaw env files with the actual `MODELSTUDIO_API_KEY` and `SCOUTSCHOLAR_SESSION_KEY`.

- [ ] **Step 2: Run the preflight script on Windows**

Run: `bash scripts/windows-preflight.sh`
Expected: Docker present, required env vars present, build/live scripts executable

- [ ] **Step 3: Start build mode on Windows**

Run: `bash scripts/start-build-mode.sh`
Expected: Postgres starts and the system remains in bounded build mode

### Task 2: Validate OpenClaw Bridge Connectivity On Windows

**Files:**
- Use: `scripts/check-openclaw-bridge.sh`
- Use: `docs/openclaw/runbooks/build-mode.md`

- [ ] **Step 1: Start `browser-use` on Windows/WSL2**

Run the existing service startup command for the Windows host.

- [ ] **Step 2: Run the bridge smoke test**

Run: `bash scripts/check-openclaw-bridge.sh`
Expected: `GET /openclaw/status` succeeds and the bounded refresh action succeeds

- [ ] **Step 3: Confirm build-mode safety**

Expected state:
- `SCOUTSCHOLAR_BUILD_MODE=true`
- `SCOUTSCHOLAR_SAFE_MODE=true`
- `SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false`
- `SCOUTSCHOLAR_SUPERVISOR_ENABLED=false`

### Task 3: Run One Real Windows Canary Lane

**Files:**
- Use: `scripts/run-canary-lane.sh`
- Use: `scripts/check-canary-artifacts.sh`
- Use: `docs/openclaw/windows-canary-checklist.md`

- [ ] **Step 1: Connect one source interactively**

Run: `bash scripts/run-canary-lane.sh scholarships360`
Expected: build-mode status resolves, source connect works, one bounded supervisor tick executes

- [ ] **Step 2: Check artifact evidence**

Run: `bash scripts/check-canary-artifacts.sh`
Expected: non-zero browser evidence and at least one relevant platform step if the canary succeeded

- [ ] **Step 3: Review the checklist**

Open and complete `docs/openclaw/windows-canary-checklist.md`

Expected: all checklist items satisfied before any move to live mode

### Task 4: Decide Whether Windows Is Ready For Live Mode

**Files:**
- Use: `docs/openclaw/windows-canary-checklist.md`
- Use: `scripts/start-live-mode.sh`

- [ ] **Step 1: Confirm go/no-go manually**

Do not enable live mode unless:
- provider auth works
- OpenClaw bridge works
- one canary reaches `review_step` or `submitted_confirmation`
- evidence is recorded

- [ ] **Step 2: If and only if the checklist is complete, start live mode**

Run:

```bash
export SCOUTSCHOLAR_LIVE_MODE_CONFIRM=true
bash scripts/start-live-mode.sh
```

Expected: browser-use and dashboard start in live mode, but final submit remains off until explicitly approved
