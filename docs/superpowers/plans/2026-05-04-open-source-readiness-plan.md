# Open-Source Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prepare ScoutSSD for public GitHub release — scrub all secrets/PII from git history and working tree, harden .gitignore, parameterize hardcoded paths/creds, create template files for personal data, add public-facing docs and preventive security tooling.

**Architecture:** Surgical hardening approach. Git history is rewritten once with git-filter-repo to remove leaked secrets/PII. Working tree files are then modified to remove hardcoded credentials, parameterize user-specific paths, and replace personal data in tests. Personal data files are gitignored and replaced with public templates. Outer-level useful files are merged into the inner repo. Finally, README/LICENSE/CONTRIBUTING/SECURITY docs and a gitleaks pre-commit hook are added.

**Tech Stack:** Python 3 (FastAPI, psycopg2, discord.py), Node.js (Next.js 14, React 18, pg), PostgreSQL (Docker), git-filter-repo, gitleaks, bash/shell scripts.

---

## Task 1: Install git-filter-repo and Scrub Git History

**Files:**
- Modify: (git history — all commits)

- [ ] **Step 1: Install git-filter-repo**
Run:
```bash
pip install git-filter-repo
```

- [ ] **Step 2: Create the filter-repo blob replacement script**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\_scrub_history.py`:
```python
import git_filter_repo as fr
import sys

replacements = [
    (b"ORIGINAL_DB_PASSWORD", b"CHANGE_ME"),
    (b"Your Name", b"Your Name"),
    (b"your.email@example.com", b"your.email@example.com"),
    (b"your-username", b"your-username"),
    (b"DISCORD_CHANNEL_ID", b"DISCORD_CHANNEL_ID"),
    (b"DISCORD_REVIEW_CHANNEL_ID", b"DISCORD_REVIEW_CHANNEL_ID"),
    (b"DISCORD_LOG_CHANNEL_ID", b"DISCORD_LOG_CHANNEL_ID"),
    (b"DISCORD_HISTORY_CHANNEL_ID", b"DISCORD_HISTORY_CHANNEL_ID"),
    (b"/home/YOUR_USERNAME", b"/home/YOUR_USERNAME"),
]

def blob_callback(blob, callback_metadata):
    for old, new in replacements:
        blob.data = blob.data.replace(old, new)

args = fr.FilteringOptions.default_options()
fr.RepoFilter(
    args,
    blob_callback=blob_callback,
).run()
```

- [ ] **Step 3: Backup the repo before rewriting**
Run:
```bash
cp -r "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD" "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD_backup_pre_scrub"
```
(On Windows/PowerShell, use `Copy-Item -Recurse`)

- [ ] **Step 4: Run the filter-repo script**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
python _scrub_history.py
```

- [ ] **Step 5: Verify scrubbing — DB password**
Run:
```bash
git log --all -p -S "ORIGINAL_DB_PASSWORD" --oneline
```
Expected: NO output (zero matches)

- [ ] **Step 6: Verify scrubbing — personal name**
Run:
```bash
git log --all -p -S "Your Name" --oneline
```
Expected: NO output (zero matches)

- [ ] **Step 7: Verify scrubbing — Discord IDs**
Run:
```bash
git log --all -p -S "DISCORD_ID_PREFIX" --oneline
```
Expected: NO output (zero matches)

- [ ] **Step 8: Verify scrubbing — hardcoded paths**
Run:
```bash
git log --all -p -S "/home/YOUR_USERNAME" --oneline
```
Expected: NO output (zero matches)

- [ ] **Step 9: Delete the scrub script and backup**
Run:
```bash
del "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\_scrub_history.py"
rmdir /s /q "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD_backup_pre_scrub"
```

- [ ] **Step 10: Commit the rewritten history**
The filter-repo already rewrites history in-place. No additional commit needed — the history is already clean. Verify with `git log --oneline` that commits still exist.

---

## Task 2: Harden .gitignore

**Files:**
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\.gitignore`

- [ ] **Step 1: Update .gitignore with all new entries**
Replace the entire `.gitignore` content with:
```
# Environment and secrets
.env
.env.local
scoutscholar.env
docker-compose.override.yml

# Python
__pycache__/
*.pyc
.venv/
.pytest_cache/

# Node
node_modules/
.next/

# Docker runtime
.docker-data/
docker-data/
Docker_Disk_Img/
logs/

# macOS artifacts
.DS_Store
__MACOSX/

# IDE
.vscode/
.idea/

# ML models (large)
mlx-models*/

# Office files (may contain personal data)
*.docx

# Personal data — real files kept locally, templates committed
obsidian-vault/00-Profile/profile-summary.md
obsidian-vault/01-Essays/*.md
obsidian-vault/03-VoiceProfile/voice-profile.json
obsidian-vault/04-System/api-usage.md
obsidian-vault/04-System/daily-log.md

# Obsidian plugin bundles (install via Obsidian plugin manager, not git)
obsidian-vault/.obsidian/plugins/

# Application data (user-specific documents)
data/

# Browser session files
*.session
sessions/

# Test/build artifacts
browser-use/test_output.txt
```

- [ ] **Step 2: Commit the updated .gitignore**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add .gitignore
git commit -m "chore: harden .gitignore for open-source readiness"
```

---

## Task 3: Remove Hardcoded Credentials from Source Code

**Files:**
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\scripts\reset_operational_data.sh:5`
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\scripts\check-canary-artifacts.sh:4`
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\db\ensure_schema.py:9,13`
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\dashboard\src\lib\db.ts:4`

- [ ] **Step 1: Fix reset_operational_data.sh**
Replace line 5:
```bash
DATABASE_URL="${DATABASE_URL:-postgresql://scoutscholar:ORIGINAL_DB_PASSWORD@localhost:5432/scoutscholar}"
```
With:
```bash
DATABASE_URL="${DATABASE_URL:?DATABASE_URL environment variable must be set}"
```

- [ ] **Step 2: Fix check-canary-artifacts.sh**
Replace line 4:
```bash
psql "${DATABASE_URL:-postgresql://scoutscholar:ORIGINAL_DB_PASSWORD@localhost:5432/scoutscholar}" -Atc "
```
With:
```bash
psql "${DATABASE_URL:?DATABASE_URL environment variable must be set}" -Atc "
```

- [ ] **Step 3: Fix db/ensure_schema.py**
Replace lines 9-13:
```python
DEFAULT_DATABASE_URL = "postgresql://scoutscholar:ORIGINAL_DB_PASSWORD@localhost:5432/scoutscholar"


def main() -> int:
    database_url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
```
With:
```python


def main() -> int:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is required")
```

- [ ] **Step 4: Fix dashboard/src/lib/db.ts**
Replace lines 3-5:
```typescript
const pool = new Pool({
  connectionString: process.env.DATABASE_URL || "postgresql://scoutscholar:ORIGINAL_DB_PASSWORD@localhost:5432/scoutscholar",
});
```
With:
```typescript
if (!process.env.DATABASE_URL) {
  throw new Error("DATABASE_URL environment variable is required");
}

const pool = new Pool({
  connectionString: process.env.DATABASE_URL,
});
```

- [ ] **Step 5: Commit credential removal**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add scripts/reset_operational_data.sh scripts/check-canary-artifacts.sh db/ensure_schema.py dashboard/src/lib/db.ts
git commit -m "security: remove all hardcoded DATABASE_URL fallbacks with real credentials"
```

---

## Task 4: Replace Personal Data in Test Files

**Files:**
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\browser-use\tests\test_application_prep.py`
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\browser-use\tests\test_main.py`
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\browser-use\tests\test_submitter.py`

- [ ] **Step 1: Update test_application_prep.py**
Replace all occurrences of `"Your Name"` with `"Jane Doe"` and `"your.email@example.com"` with `"jane.doe@example.com"` and `"https://www.linkedin.com/in/your-username/"` with `"https://www.linkedin.com/in/jane-doe-example/"` and `"5551234567"` with `"5551234567"`.

Specifically, replace the `_fact_map()` function at the top (lines 1-11) with:
```python
def _fact_map():
    return {
        "full_name": "Jane Doe",
        "email": "jane.doe@example.com",
        "phone": "5551234567",
        "linkedin_url": "https://www.linkedin.com/in/jane-doe-example/",
        "university": "University of California, Santa Cruz",
        "major": "Double major: Computer Science (B.S.) & Cognitive Science",
        "university_gpa": "3.4",
        "citizenship_status": "US Citizen",
    }
```

Then replace all remaining occurrences of `"Your Name"` with `"Jane Doe"` and `"your.email@example.com"` with `"jane.doe@example.com"` and `"https://www.linkedin.com/in/your-username/"` with `"https://www.linkedin.com/in/jane-doe-example/"` throughout the file. There are many occurrences in the test assertions — replace them all using a find-and-replace approach.

- [ ] **Step 2: Update test_main.py**
In `test_build_submitter_packet_prefers_structured_packet_over_raw_draft` (around line 69), replace:
```python
{"field_name": "full_name", "value": "Your Name", "source_type": "fact_ledger"},
```
With:
```python
{"field_name": "full_name", "value": "Jane Doe", "source_type": "fact_ledger"},
```

In `test_discover_standard_documents_classifies_known_files` (around line 117), replace:
```python
(tmp_path / "ORIGINAL_NAME Resume.pdf").write_text("resume")
```
With:
```python
(tmp_path / "Jane Doe Resume.pdf").write_text("resume")
```

And update the assertion on line 124:
```python
assert [document["filename"] for document in documents] == ["ORIGINAL_NAME Resume.pdf", "Unofficial Transcript.pdf"]
```
With:
```python
assert [document["filename"] for document in documents] == ["Jane Doe Resume.pdf", "Unofficial Transcript.pdf"]
```

And update the path assertion on line 125-128:
```python
assert [document["path"] for document in documents] == [
    str(tmp_path / "ORIGINAL_NAME Resume.pdf"), str(tmp_path / "Unofficial Transcript.pdf"),
]
```
With:
```python
assert [document["path"] for document in documents] == [
    str(tmp_path / "Jane Doe Resume.pdf"), str(tmp_path / "Unofficial Transcript.pdf"),
]
```

In `test_discover_standard_documents_returns_manifest_metadata` (around line 134), replace:
```python
resume = tmp_path / "ORIGINAL_NAME Resume.pdf"
```
With:
```python
resume = tmp_path / "Jane Doe Resume.pdf"
```

And the assertion on line 140:
```python
assert documents[0]["filename"] == "ORIGINAL_NAME Resume.pdf"
```
With:
```python
assert documents[0]["filename"] == "Jane Doe Resume.pdf"
```

- [ ] **Step 3: Update test_submitter.py**
Replace all occurrences of `"Your Name"` with `"Jane Doe"` in `test_format_submission_packet_includes_structured_fields_and_essay` and `test_format_submission_packet_marks_missing_fields_and_omits_blank_values`. The exact lines contain:
```python
{"field_name": "full_name", "value": "Your Name", "source_type": "fact_ledger"},
```
Replace with:
```python
{"field_name": "full_name", "value": "Jane Doe", "source_type": "fact_ledger"},
```

And the assertion:
```python
assert "- full_name: Your Name" in packet
```
Replace with:
```python
assert "- full_name: Jane Doe" in packet
```

There are multiple occurrences — find and replace all instances of `"Your Name"` with `"Jane Doe"` in this file.

- [ ] **Step 4: Run tests to verify replacements don't break anything**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\browser-use"
python -m pytest tests/test_application_prep.py tests/test_main.py tests/test_submitter.py -v --no-header -x 2>&1 | tail -20
```
Note: Some tests may require DATABASE_URL which may not be available in the test environment. Focus on the unit tests that don't require DB — they should all pass with the renamed data.

- [ ] **Step 5: Commit test data depersonalization**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add browser-use/tests/test_application_prep.py browser-use/tests/test_main.py browser-use/tests/test_submitter.py
git commit -m "chore: replace personal PII in test data with generic placeholder values"
```

---

## Task 5: Fix populate_profile_fields.py Defaults

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\scripts\populate_profile_fields.py` (merge from outer level with fixes)

- [ ] **Step 1: Create the cleaned-up populate_profile_fields.py**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\scripts\populate_profile_fields.py`:
```python
#!/usr/bin/env python3
"""One-time script to populate fact_ledger with student profile fields.

These fields are read by application_prep.build_canonical_fields() to fill
application form fields during the preparation pipeline.

Usage:
    STUDENT_NAME="Your Name" STUDENT_EMAIL="you@example.com" \
    STUDENT_SCHOOL="Your University" STUDENT_MAJOR="Your Major" \
    python populate_profile_fields.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "browser-use"))
from db import get_database_url
import psycopg2

db_url = get_database_url()
conn = psycopg2.connect(db_url)

STUDENT_NAME = os.getenv("STUDENT_NAME")
STUDENT_EMAIL = os.getenv("STUDENT_EMAIL")
STUDENT_SCHOOL = os.getenv("STUDENT_SCHOOL")
STUDENT_MAJOR = os.getenv("STUDENT_MAJOR")

missing = [v for v, n in [(STUDENT_NAME, "STUDENT_NAME"), (STUDENT_EMAIL, "STUDENT_EMAIL"), (STUDENT_SCHOOL, "STUDENT_SCHOOL"), (STUDENT_MAJOR, "STUDENT_MAJOR")] if not v]
if missing:
    print(f"ERROR: Required environment variables not set: {', '.join(missing)}", file=sys.stderr)
    print("Usage: STUDENT_NAME='...' STUDENT_EMAIL='...' STUDENT_SCHOOL='...' STUDENT_MAJOR='...' python populate_profile_fields.py", file=sys.stderr)
    sys.exit(1)

PROFILE_FIELDS = [
    ("full_name", STUDENT_NAME, "identity", "student_profile"),
    ("first_name", STUDENT_NAME.split()[0], "identity", "student_profile"),
    ("last_name", STUDENT_NAME.split()[-1], "identity", "student_profile"),
    ("email", STUDENT_EMAIL, "identity", "student_profile"),
    ("school", STUDENT_SCHOOL, "identity", "student_profile"),
    ("university", STUDENT_SCHOOL, "identity", "student_profile"),
    ("college", STUDENT_SCHOOL, "identity", "student_profile"),
    ("major", STUDENT_MAJOR, "identity", "student_profile"),
    ("field_of_study", STUDENT_MAJOR, "identity", "student_profile"),
    ("preferred_name", STUDENT_NAME.split()[0], "identity", "student_profile"),
]

with conn.cursor() as cur:
    for key, value_text, category, source_path in PROFILE_FIELDS:
        cur.execute(
            """INSERT INTO fact_ledger (key, value_text, category, source_path, source_reference, confidence)
            VALUES (%s, %s, %s, %s, %s, 1.0)
            ON CONFLICT (key) DO UPDATE SET
            value_text = EXCLUDED.value_text,
            category = EXCLUDED.category,
            source_path = EXCLUDED.source_path,
            source_reference = EXCLUDED.source_reference,
            confidence = EXCLUDED.confidence,
            updated_at = NOW()""",
            (key, value_text, category, source_path, "populate_profile_fields.py"),
        )
    conn.commit()

    cur.execute(
        "SELECT COUNT(*) FROM fact_ledger WHERE source_path = %s",
        ("student_profile",),
    )
    count = cur.fetchone()[0]
    print(f"Populated {count} profile fields in fact_ledger")
    conn.close()
```

- [ ] **Step 2: Commit**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add scripts/populate_profile_fields.py
git commit -m "feat: add populate_profile_fields.py with env-var-only config (no hardcoded PII)"
```

---

## Task 6: Merge Systemd Service Files with Parameterized Paths

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\systemd\scoutscholar-api.service`
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\systemd\scoutscholar-discord.service`
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\systemd\scoutscholar-dashboard.service`

- [ ] **Step 1: Create infra/systemd directory**
Run:
```bash
mkdir -p "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\systemd"
```

- [ ] **Step 2: Create scoutscholar-api.service**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\systemd\scoutscholar-api.service`:
```ini
[Unit]
Description=ScoutScholar Browser-Use API (system service)
DefaultDependencies=no
After=scoutscholar.target network-online.target basic.target
Wants=network-online.target
PartOf=scoutscholar.target

[Service]
Type=simple
WorkingDirectory=%h/ScoutSSD/browser-use
EnvironmentFile=%h/.config/scoutscholar/scoutscholar.env
ExecStartPre=-/usr/bin/fuser -k 8000/tcp
ExecStartPre=-/usr/bin/sleep 2
ExecStart=/usr/bin/sudo -u %U -E %h/ScoutSSD/scripts/start-browser-use-wsl.sh
Restart=always
RestartSec=10
TimeoutStartSec=120
TimeoutStopSec=30
KillMode=control-group
OOMPolicy=continue

[Install]
WantedBy=scoutscholar.target
```

- [ ] **Step 3: Create scoutscholar-discord.service**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\systemd\scoutscholar-discord.service`:
```ini
[Unit]
Description=ScoutScholar Discord Bot
DefaultDependencies=no
After=scoutscholar.target scoutscholar-api.service network-online.target basic.target
Wants=network-online.target
PartOf=scoutscholar.target

[Service]
Type=simple
WorkingDirectory=%h/ScoutSSD/browser-use
EnvironmentFile=%h/.config/scoutscholar/scoutscholar.env
ExecStart=/usr/bin/sudo -u %U -E /usr/bin/python3 %h/ScoutSSD/browser-use/discord_bot.py
Restart=always
RestartSec=10
TimeoutStartSec=30
TimeoutStopSec=15

[Install]
WantedBy=scoutscholar.target
```

- [ ] **Step 4: Create scoutscholar-dashboard.service**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\systemd\scoutscholar-dashboard.service`:
```ini
[Unit]
Description=ScoutScholar Dashboard
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=%u
WorkingDirectory=%h/ScoutSSD/dashboard
ExecStart=/usr/bin/npm run dev -- --port 3001
Restart=on-failure
RestartSec=10
Environment=NODE_ENV=development

[Install]
WantedBy=multi-user.target
```

- [ ] **Step 5: Commit systemd service files**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add infra/systemd/
git commit -m "feat: add parameterized systemd service files for Linux deployment"
```

---

## Task 7: Merge Windows WSL Keepalive Scripts

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\windows\wsl_keepalive.bat`
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\windows\keep_wsl_alive.vbs`

- [ ] **Step 1: Create infra/windows directory**
Run:
```bash
mkdir -p "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\windows"
```

- [ ] **Step 2: Create wsl_keepalive.bat**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\windows\wsl_keepalive.bat`:
```bat
@echo off
REM ScoutScholar WSL Keepalive - prevents WSL2 from terminating the VM
REM Keeps a persistent WSL connection open so WSL2 never triggers idle shutdown
REM Install: copy to Windows Startup folder (shell:startup)
REM or run: start /min wsl_keepalive.bat

title ScoutScholar WSL Keepalive
:loop
wsl -d Ubuntu-24.04 -u root -e sleep infinity
timeout /t 5 /nobreak >nul
goto loop
```

- [ ] **Step 3: Create keep_wsl_alive.vbs**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\infra\windows\keep_wsl_alive.vbs`:
```vbs
Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "wsl -d Ubuntu-24.04 -u root -e bash -c 'exec sleep infinity'", 0, False
```

- [ ] **Step 4: Commit**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add infra/windows/
git commit -m "feat: add WSL keepalive scripts for Windows deployment"
```

---

## Task 8: Merge Outer Migration File

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\db\migrations\0013_cleanup_dead_tables_and_add_source_alert_column.sql`

- [ ] **Step 1: Create db/migrations directory**
Run:
```bash
mkdir -p "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\db\migrations"
```

- [ ] **Step 2: Copy migration file**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\db\migrations\0013_cleanup_dead_tables_and_add_source_alert_column.sql`:
```sql
-- 0013: Drop dead tables, add source alert column, update submission status constraint
DROP TABLE IF EXISTS telegram_notifications;
DROP TABLE IF EXISTS voice_profiles;

ALTER TABLE source_connections ADD COLUMN IF NOT EXISTS last_alert_at TIMESTAMPTZ;

ALTER TABLE submissions DROP CONSTRAINT IF EXISTS submissions_status_check;
ALTER TABLE submissions ADD CONSTRAINT submissions_status_check
CHECK (status IN ('pending_review', 'submitted', 'failed', 'confirmed', 'unverifiable'));
```

- [ ] **Step 3: Commit**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add db/migrations/
git commit -m "feat: add migration 0013 for dead table cleanup and source alert column"
```

---

## Task 9: Create Template Files for Personal Data

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\obsidian-vault\00-Profile\profile-template.md`
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\obsidian-vault\01-Essays\essay-template.md`
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\obsidian-vault\03-VoiceProfile\voice-profile-template.json`

- [ ] **Step 1: Create profile-template.md**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\obsidian-vault\00-Profile\profile-template.md`:
```markdown
---
name: Your Name
preferred_name: Nickname
pronouns: they/them
email: your.email@example.com
phone: "5551234567"
date_of_birth: MM/DD/YYYY
city: Your City
state: Your State
country: Your Country
school: Your University
school_short: UNIV
major: "Your Major"
minor: ""
concentration: ""
year: Your Year
expected_graduation: MM/YYYY
gpa: "X.X"
major_gpa: ""
sat_score: ""
act_score: ""
units_completed: ""
units_planned: ""
transfer_student: false
first_generation: false
us_citizen: true
permanent_resident: false
---

# Student Profile

## Identity & Demographics
- **Full Legal Name:** Your Name
- **Preferred Name:** Nickname
- **Pronouns:** they/them
- **Ethnicity/Race:** _
- **First-Generation College Student:** No
- **Transfer Student:** No
- **Veteran Status:** No
- **Disability Status:** None
- **Languages Spoken:** English

## Contact
- **Email:** your.email@example.com
- **Phone:** 555-123-4567
- **LinkedIn:** https://www.linkedin.com/in/your-profile/

## Academic
- **Major:** Your Major
- **GPA:** X.X
- **School:** Your University

## Financial
- **FAFSA SAI:** (if applicable)
- **Financial Need Level:** (high/medium/low)

## Work Experience
- (List relevant work experience)

## Extracurriculars
- (List relevant activities)

## Additional Notes
- (Any other information useful for scholarship applications)
```

- [ ] **Step 2: Create essay-template.md**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\obsidian-vault\01-Essays\essay-template.md`:
```markdown
---
scholarship: Scholarship Name
prompt: "Write the essay prompt here."
word_limit: 500
status: draft
created: YYYY-MM-DD
updated: YYYY-MM-DD
---

# Scholarship Name - Essay

## Prompt
Write the essay prompt here.

## Draft
Write your essay content here. The essay engine uses this file to generate and refine application essays.

## Notes
- Keep your personal stories and experiences here
- The essay engine will use your voice profile to match your writing style
- Mark status as "ready" when the essay is finalized
```

- [ ] **Step 3: Create voice-profile-template.json**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\obsidian-vault\03-VoiceProfile\voice-profile-template.json`:
```json
{
  "avg_sentence_length": 18,
  "vocabulary_complexity": "medium",
  "rhetorical_moves": [
    "establishing context",
    "narrative storytelling",
    "personal reflection",
    "demonstrating growth",
    "connecting past to future",
    "posing a question"
  ],
  "tone": "reflective and determined",
  "common_themes": [
    "overcoming challenges",
    "personal growth",
    "adaptability",
    "resilience",
    "self-discovery"
  ],
  "structural_patterns": [
    "chronological narrative",
    "problem-solution structure",
    "anecdotal evidence",
    "reflection on experience"
  ],
  "stylistic_quirks": [
    "use of internal monologue",
    "direct address to the reader",
    "vivid sensory details",
    "metaphorical language"
  ],
  "banned_ai_phrases": [
    "in conclusion",
    "it is important to note",
    "furthermore",
    "delve into",
    "tapestry of",
    "navigating the complexities"
  ],
  "contraction_rate": 0.3,
  "avg_paragraph_length": 4,
  "burstiness": 0.7
}
```

- [ ] **Step 4: Remove profile-summary.md from git tracking (if tracked)**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git rm --cached "obsidian-vault/00-Profile/profile-summary.md" 2>/dev/null || true
git rm --cached "obsidian-vault/01-Essays/*.md" 2>/dev/null || true
git rm --cached "obsidian-vault/03-VoiceProfile/voice-profile.json" 2>/dev/null || true
git rm --cached "obsidian-vault/04-System/api-usage.md" 2>/dev/null || true
git rm --cached "obsidian-vault/04-System/daily-log.md" 2>/dev/null || true
git rm --cached "obsidian-vault/.obsidian/plugins/" -r 2>/dev/null || true
git rm --cached "browser-use/test_output.txt" 2>/dev/null || true
git rm --cached "data/" -r 2>/dev/null || true
```

- [ ] **Step 5: Commit template files**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add obsidian-vault/00-Profile/profile-template.md obsidian-vault/01-Essays/essay-template.md obsidian-vault/03-VoiceProfile/voice-profile-template.json
git add -u
git commit -m "feat: add public template files for profile, essays, and voice profile; gitignore real personal data"
```

---

## Task 10: Update .env.example

**Files:**
- Modify: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\.env.example`

- [ ] **Step 1: Update .env.example with missing variables and better documentation**
Replace the entire content of `.env.example` with:
```bash
# ============================================================
# ScoutSSD - Environment Configuration
# ============================================================
# Copy this file to .env and fill in your real values.
# NEVER commit your .env file — it is gitignored by default.

# ── PostgreSQL ──────────────────────────────────────────────
POSTGRES_USER=scoutscholar
POSTGRES_PASSWORD=CHANGE_ME
POSTGRES_DB=scoutscholar
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
DATABASE_URL=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@${POSTGRES_HOST}:${POSTGRES_PORT}/${POSTGRES_DB}

# ── AI Providers ────────────────────────────────────────────
# Get a Gemini key free at: https://aistudio.google.com
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_FLASH_LITE_MODEL=gemini-2.5-flash-lite-preview
GEMINI_FLASH_MODEL=gemini-2.5-flash-preview

# Get an OpenRouter key at: https://openrouter.ai
OPENROUTER_API_KEY=your_openrouter_api_key_here
OPENROUTER_MODEL=deepseek/deepseek-r1:free

# Optional: OpenAI (if using OpenAI models)
OPENAI_API_KEY=your_openai_api_key_here

# ── Browser-use Model Routing ───────────────────────────────
MODEL_PROVIDER=modelstudio
BROWSER_USE_API_KEY=your_browser_use_api_key_here
MODELSTUDIO_API_KEY=your_modelstudio_api_key_here
MODELSTUDIO_BASE_URL=https://api.modelstudio.ai/v1
MINIMAX_API_KEY=your_minimax_api_key_here
MINIMAX_BASE_URL=https://api.minimax.chat/v1
SCOUTSCHOLAR_LOCAL_LLM_ENABLED=false
SCOUTSCHOLAR_BROWSER_USE_CLOUD=false
SCOUTSCHOLAR_BROWSER_CDP_URL=
BROWSER_USE_CDP_URL=

# ── Local MLX Model (macOS Apple Silicon) ───────────────────
MLX_MODEL_SERVER_URL=http://host.docker.internal:8080/v1/chat/completions
MLX_MODEL_NAME=mlx-community/Phi-4-14B-4bit
MLX_PORT=8080

# ── Browser-use Service ─────────────────────────────────────
BROWSER_USE_PORT=8000
BROWSER_USE_HEADLESS=true

# ── Dashboard ───────────────────────────────────────────────
DASHBOARD_PORT=3001
SCOUTSCHOLAR_TIME_ZONE=America/Los_Angeles
NEXT_PUBLIC_SCOUTSCHOLAR_TIME_ZONE=America/Los_Angeles
NEXT_PUBLIC_DASHBOARD_REFRESH_MS=20000

# ── Obsidian Local REST API ─────────────────────────────────
# Install the "Local REST API" plugin in Obsidian and copy the API key
OBSIDIAN_API_URL=http://host.docker.internal:27123
OBSIDIAN_API_KEY=your_obsidian_rest_api_key_here
OBSIDIAN_VAULT_PATH=/obsidian-vault

# ── Application Settings ────────────────────────────────────
MAX_DAILY_SUBMISSIONS=8
MIN_SUBMISSION_GAP_HOURS=4
AUTO_SUBMIT_ENABLED=false
SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT=true
SCOUTSCHOLAR_SUPERVISOR_ENABLED=true
SCOUTSCHOLAR_BOOTSTRAP_FROM_CHROME_PROFILE=true
SCOUTSCHOLAR_CHROME_PROFILE_NAME=Default
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
SCOUTSCHOLAR_BUILD_MODE=true
SCOUTSCHOLAR_SAFE_MODE=true

# Generate a random secret: python -c "import secrets; print(secrets.token_hex(32))"
SCOUTSCHOLAR_OPERATOR_TOKEN=replace_with_a_random_secret
SCOUTSCHOLAR_CALLBACK_SECRET=replace_with_a_random_secret
SCOUTSCHOLAR_SESSION_KEY=replace_with_a_fernet_key_if_needed

# Path to your documents directory (resumes, transcripts, etc.)
SCOUTSCHOLAR_DOCUMENTS_DIR=/path/to/scoutscholar/data/application-docs

# ── Profile ─────────────────────────────────────────────────
# Copy obsidian-vault/00-Profile/profile-template.md to profile-summary.md
# and fill in your real data. The real file is gitignored.
PROFILE_SUMMARY_PATH=obsidian-vault/00-Profile/profile-summary.md

# ── Discord Review Notifications ────────────────────────────
# Create a Discord bot at: https://discord.com/developers/applications
DISCORD_BOT_TOKEN=your_discord_bot_token_here
DISCORD_REVIEW_CHANNEL_ID=your_review_channel_id_here
DISCORD_ERROR_CHANNEL_ID=your_error_channel_id_here
DISCORD_DIGEST_CHANNEL_ID=your_digest_channel_id_here
SCOUTSCHOLAR_OPS_URL=http://localhost:8000

# ── Security ────────────────────────────────────────────────
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://localhost:8000
APP_VERSION=dev

# ── Monitoring & Extraction ─────────────────────────────────
SCOUTSCHOLAR_FIELD_DISCOVERY_ENABLED=true
SCOUTSCHOLAR_SESSION_STALE_DAYS=7
SCOUTSCHOLAR_GEMINI_VISION_ENABLED=false
SUPERVISOR_TICK_SECONDS=30

# ── Supervisor Scheduling ───────────────────────────────────
SCOUTSCHOLAR_TICK_INTERVAL=300
SCOUTSCHOLAR_SCRAPE_INTERVAL=12
SCOUTSCHOLAR_MAX_TICKS=0

# ── Database Connection Retry ───────────────────────────────
DB_MAX_RETRIES=3
DB_RETRY_DELAY=1
```

- [ ] **Step 2: Commit**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add .env.example
git commit -m "docs: improve .env.example with section headers, instructions, and secret generation tips"
```

---

## Task 11: Create README.md

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\README.md`

- [ ] **Step 1: Create README.md**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\README.md`:
```markdown
# ScoutSSD

An autonomous scholarship discovery and application pipeline. ScoutSSD scrapes scholarship sources, evaluates eligibility, generates tailored application essays using your personal voice profile, and manages the submission pipeline — with human-in-the-loop review via a web dashboard and Discord notifications.

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│   Scraper    │────▶│  Supervisor   │────▶│  Dashboard   │
│  (sources)   │     │  (pipeline)   │     │  (Next.js)   │
└─────────────┘     └──────┬───────┘     └─────────────┘
                           │
                    ┌──────▼───────┐
                    │  Essay Engine │
                    │  (LLM + voice)│
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐     ┌─────────────┐
                    │   Submitter   │────▶│   Discord    │
                    │  (browser-use)│     │    Bot       │
                    └──────────────┘     └─────────────┘
```

**Stack:** Python (FastAPI) + Node.js (Next.js 14) + PostgreSQL (Docker) + Obsidian vault (profile/essays)

## Features

- **Multi-source scholarship scraping** — configurable JSON source definitions with automatic pagination and deduplication
- **Eligibility qualification** — rule-based filtering using your profile data
- **AI essay generation** — Gemini/OpenRouter-powered essay writing with voice profile matching and anti-AI-detection post-processing
- **Browser-use form submission** — automated form filling via Playwright with human review gates
- **Discord review workflow** — approve/deny/skip scholarships directly from Discord with slash commands
- **Web dashboard** — real-time pipeline status, preparation queue, and submission tracking
- **Safe mode & build mode** — configurable safety gates prevent accidental submissions
- **Windows + WSL2 support** — runs on Windows with WSL2 for Linux services

## Quick Start

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with WSL2 backend on Windows)
- [Node.js 18+](https://nodejs.org/)
- [Python 3.11+](https://www.python.org/)
- [Obsidian](https://obsidian.md/) (optional, for profile/essay management)

### Setup

1. **Clone and configure:**
   ```bash
   git clone https://github.com/YOUR_USERNAME/ScoutSSD.git
   cd ScoutSSD
   cp .env.example .env
   # Edit .env with your real values — see .env.example for instructions
   ```

2. **Set up your profile:**
   ```bash
   cp obsidian-vault/00-Profile/profile-template.md obsidian-vault/00-Profile/profile-summary.md
   # Fill in your real data in profile-summary.md (it's gitignored)
   ```

3. **Start services:**
   ```bash
   docker compose up -d
   ./scripts/setup.sh
   ```

4. **Access the dashboard:** http://localhost:3001

See [QUICKSTART.md](QUICKSTART.md) for detailed setup instructions.

## Configuration

All configuration is via environment variables. Copy `.env.example` to `.env` and fill in your values. Key variables:

| Variable | Description | Required |
|----------|-------------|----------|
| `DATABASE_URL` | PostgreSQL connection string | Yes |
| `GEMINI_API_KEY` | Google Gemini API key | Yes |
| `DISCORD_BOT_TOKEN` | Discord bot token (for review notifications) | Optional |
| `SCOUTSCHOLAR_BUILD_MODE` | Enable build mode (no real submissions) | Recommended |
| `SCOUTSCHOLAR_SAFE_MODE` | Enable safety gates | Recommended |

## Project Structure

```
ScoutSSD/
├── browser-use/          # Python FastAPI service (scraper, supervisor, essay engine, submitter)
│   ├── main.py           # API endpoints and startup
│   ├── supervisor.py     # Pipeline orchestrator
│   ├── essay_engine.py   # AI essay generation
│   ├── discord_bot.py    # Discord review notifications
│   └── tests/            # Python test suite
├── dashboard/            # Next.js 14 web dashboard
│   └── src/              # React components and pages
├── db/                   # Database schema and migrations
│   └── init.sql          # Full PostgreSQL schema
├── scripts/              # Startup, setup, and utility scripts
├── source_configs/       # JSON scholarship source definitions
├── obsidian-vault/       # Profile, essays, and voice profile (templates committed, real data gitignored)
├── infra/                # Systemd services and Windows WSL scripts
└── docs/                 # Documentation
```

## Development

```bash
# Run Python tests
cd browser-use && python -m pytest tests/ -v

# Run dashboard tests
cd dashboard && npm test

# Start in development mode
docker compose up -d
./scripts/start-all.sh
```

## Safety

ScoutSSD has multiple safety mechanisms to prevent unintended scholarship submissions:

- **Build Mode** (`SCOUTSCHOLAR_BUILD_MODE=true`) — prevents any real submissions
- **Safe Mode** (`SCOUTSCHOLAR_SAFE_MODE=true`) — adds confirmation gates
- **Auto-submit disabled by default** — requires explicit `AUTO_SUBMIT_ENABLED=true`
- **Final submit disabled by default** — requires `SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=true`
- **Discord review workflow** — human approval required before submission

## License

[MIT](LICENSE)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines. See [SECURITY.md](SECURITY.md) for reporting vulnerabilities.
```

- [ ] **Step 2: Commit**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add README.md
git commit -m "docs: add README.md with architecture overview, features, and setup instructions"
```

---

## Task 12: Create LICENSE, CONTRIBUTING.md, and SECURITY.md

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\LICENSE`
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\CONTRIBUTING.md`
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\SECURITY.md`

- [ ] **Step 1: Create MIT LICENSE**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\LICENSE`:
```
MIT License

Copyright (c) 2026 Your Name

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

- [ ] **Step 2: Create CONTRIBUTING.md**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\CONTRIBUTING.md`:
```markdown
# Contributing to ScoutSSD

Thank you for your interest in contributing! Here are some guidelines to get started.

## Development Setup

1. Fork the repository and clone your fork
2. Copy `.env.example` to `.env` and fill in your values
3. Run `docker compose up -d` to start PostgreSQL
4. Run `./scripts/setup.sh` to initialize the database schema

## Code Style

- **Python:** Follow PEP 8. Use type hints. Keep functions focused.
- **TypeScript/React:** Follow the existing ESLint config. Use functional components with hooks.
- **Shell scripts:** Use `set -euo pipefail`. Prefer environment variables over hardcoded paths.
- **Tests:** Write tests for new functionality. Run existing tests before submitting PRs.

## Pull Request Process

1. Create a feature branch from `main`
2. Make your changes with clear, descriptive commits
3. Add tests for any new functionality
4. Ensure all existing tests pass
5. Submit a PR with a description of what changed and why

## Security

**Never commit real API keys, passwords, or personal data.** The `.env` file is gitignored. If you accidentally commit a secret, see [SECURITY.md](SECURITY.md) for reporting instructions.

## Questions?

Open an issue on GitHub for bugs, feature requests, or questions.
```

- [ ] **Step 3: Create SECURITY.md**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\SECURITY.md`:
```markdown
# Security Policy

## Reporting Vulnerabilities

If you discover a security vulnerability in ScoutSSD, please report it responsibly:

- **Do not** open a public GitHub issue
- **Do** email the maintainer directly or use GitHub's private vulnerability reporting feature

We will acknowledge your report within 48 hours and provide a fix timeline.

## Secret Leaks

If you find that real API keys, passwords, or personal data have been committed to the repository:

1. Do not publicly disclose the leaked secret
2. Report it privately so the secret can be rotated and the commit removed
3. The secret owner should immediately rotate the compromised credential

## Pre-commit Protection

This repository uses [gitleaks](https://github.com/gitleaks/gitleaks) as a pre-commit hook to prevent accidental secret commits. If the hook blocks your commit, check for accidentally included credentials.
```

- [ ] **Step 4: Commit all three files**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add LICENSE CONTRIBUTING.md SECURITY.md
git commit -m "docs: add MIT LICENSE, CONTRIBUTING.md, and SECURITY.md"
```

---

## Task 13: Add .gitattributes for Line Ending Normalization

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\.gitattributes`

- [ ] **Step 1: Create .gitattributes**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\.gitattributes`:
```
# Normalize line endings to LF
* text=auto eol=lf

# Shell scripts must use LF
*.sh text eol=lf
*.bash text eol=lf

# Windows scripts use CRLF
*.bat text eol=crlf
*.cmd text eol=crlf
*.vbs text eol=crlf
*.ps1 text eol=crlf

# Binary files
*.png binary
*.jpg binary
*.jpeg binary
*.gif binary
*.ico binary
*.pdf binary
*.zip binary
*.gz binary
*.tar binary
*.session binary
```

- [ ] **Step 2: Commit**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add .gitattributes
git commit -m "chore: add .gitattributes for cross-platform line ending normalization"
```

---

## Task 14: Add Gitleaks Pre-commit Hook

**Files:**
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\.gitleaks.toml`
- Create: `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\.pre-commit-config.yaml`
- Modify: (git hooks)

- [ ] **Step 1: Create .gitleaks.toml configuration**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\.gitleaks.toml`:
```toml
title = "ScoutSSD Gitleaks Config"

[extend]
useDefault = true

[[rules]]
id = "scoutssd-database-url"
description = "Hardcoded DATABASE_URL with password"
regex = '''postgresql://[^:]+:[^@]+@'''
tags = ["secret", "database"]

[[allowlist]]
description = "Allow .env.example placeholders"
paths = ['''.env\.example$''']

[[allowlist]]
description = "Allow template files"
paths = ['''profile-template\.md$''', '''essay-template\.md$''', '''voice-profile-template\.json$''']
```

- [ ] **Step 2: Create .pre-commit-config.yaml**
Create file `C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\.pre-commit-config.yaml`:
```yaml
repos:
  - repo: https://github.com/gitleaks/gitleaks
    rev: v8.21.2
    hooks:
      - id: gitleaks
```

- [ ] **Step 3: Install pre-commit and gitleaks**
Run:
```bash
pip install pre-commit
pre-commit install
```
Also install gitleaks: download from https://github.com/gitleaks/gitleaks/releases and add to PATH.

- [ ] **Step 4: Run gitleaks on the current repo to verify no secrets remain**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
gitleaks detect --no-git -v
```
Expected: No leaks found (or only false positives in .env.example)

- [ ] **Step 5: Commit gitleaks config files**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git add .gitleaks.toml .pre-commit-config.yaml
git commit -m "security: add gitleaks pre-commit hook configuration"
```

---

## Task 15: Final Verification Scan

**Files:**
- (no files modified — verification only)

- [ ] **Step 1: Scan working tree for remaining secrets**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
gitleaks detect --no-git -v
```
Expected: Zero leaks (excluding .env.example allowlisted entries)

- [ ] **Step 2: Scan git history for remaining secrets**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
gitleaks detect -v
```
Expected: Zero leaks

- [ ] **Step 3: Manual PII scan of tracked files**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git ls-files | ForEach-Object { Select-String -Path $_ -Pattern "ORIGINAL_FIRST|ORIGINAL_LAST|eliezer\.rappeport|your-username|210-870|5551234567|/home/YOUR_USERNAME" -ErrorAction SilentlyContinue }
```
Expected: Zero matches (all personal data should be in gitignored files only)

- [ ] **Step 4: Verify .env is gitignored**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD"
git check-ignore .env
```
Expected: `.env` (confirms it's gitignored)

- [ ] **Step 5: Verify all tests still pass**
Run:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\browser-use"
python -m pytest tests/ -v --no-header -x 2>&1 | tail -30
```
And:
```bash
cd "C:\Users\YOUR_USERNAME\Downloads\ScoutSSD\ScoutSSD\dashboard"
npm test 2>&1 | tail -30
```

- [ ] **Step 6: Final commit — clean up any remaining issues**
If any issues are found, fix them and commit. If everything passes, no commit needed.

---

## Execution Order Summary

| Task | Description | Dependencies |
|------|-------------|-------------|
| 1 | Git history scrubbing | None — must be first |
| 2 | Harden .gitignore | After Task 1 |
| 3 | Remove hardcoded credentials | After Task 1 |
| 4 | Replace personal data in tests | After Task 1 |
| 5 | Fix populate_profile_fields.py | None |
| 6 | Merge systemd services | None |
| 7 | Merge WSL keepalive scripts | None |
| 8 | Merge migration file | None |
| 9 | Create template files + untrack real data | After Task 2 |
| 10 | Update .env.example | None |
| 11 | Create README.md | None |
| 12 | Create LICENSE, CONTRIBUTING, SECURITY | None |
| 13 | Add .gitattributes | None |
| 14 | Add gitleaks pre-commit hook | None |
| 15 | Final verification scan | After all tasks |

Tasks 3-14 can be parallelized (after Task 1 and 2). Task 15 runs last.
