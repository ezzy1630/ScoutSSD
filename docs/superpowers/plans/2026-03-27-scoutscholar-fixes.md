# ScoutScholar v3 — Fix All Problems Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix every bug and gap identified in the MacBook-phase audit: real browser scraping, working submitter LLM, correct model IDs, missing workflows, missing Obsidian structure, and a Dockerized dashboard.

**Architecture:** Browser-Use service gains dual-mode scraping (Browser-Use Agent for JS-heavy sites, HTTP+AI for static pages); scrape_method field in source configs controls routing. All four n8n workflow gaps are filled. Obsidian vault gets correct folder structure. Dashboard gets a Dockerfile and is added to docker-compose.

**Tech Stack:** Python 3.11 / FastAPI / browser-use / langchain-google-genai / langchain-openai / n8n / Next.js 14 / PostgreSQL 16 / Docker

---

## File Map

| File | Action | Reason |
|---|---|---|
| `browser-use/requirements.txt` | Modify | Add langchain-google-genai, langchain-openai |
| `browser-use/scraper.py` | Rewrite | Add real Browser-Use agent for JS sites, HTTP fallback for static |
| `browser-use/submitter.py` | Rewrite | Fix `llm=None` crash; add LLM init with MLX primary / Gemini fallback |
| `source_configs/*.json` (all 5 existing) | Modify | Add `scrape_method` field |
| `source_configs/ucsc_cs_dept.json` | Create | Missing UCSC CS Department source |
| `source_configs/scholarshipowl.json` | Create | Missing ScholarshipOwl source |
| `source_configs/google_scholarship.json` | Create | STEM-specific source |
| `source_configs/microsoft_scholarship.json` | Create | STEM-specific source |
| `source_configs/palantir_scholarship.json` | Create | STEM-specific source |
| `source_configs/swe_scholarships.json` | Create | SWE scholarship source |
| `.env.example` | Modify | Fix OBSIDIAN_API_URL (http + port 27123), fix OPENROUTER_MODEL, add OPENAI_API_KEY |
| `n8n-workflows/obsidian_watcher.json` | Rewrite | Fix URL (https→http, 27124→27123), fix interval (30min→10min) |
| `n8n-workflows/daily_discovery.json` | Rewrite | Add all sources; add Obsidian note creation step after INSERT |
| `n8n-workflows/score_new.json` | Modify | Fix OpenRouter model default (→deepseek-r1:free) |
| `n8n-workflows/draft_queue.json` | Modify | Fix Obsidian URL default |
| `n8n-workflows/route_to_tier.json` | Create | Archive low-score scholarships; direct no-essay high-scorers |
| `n8n-workflows/deadline_monitor.json` | Create | Every 6h: alert on <7-day deadlines to Obsidian |
| `n8n-workflows/weekly_digest.json` | Create | Sunday 9AM: write stats summary to Obsidian |
| `n8n-workflows/voice_profiler.json` | Create | Manual trigger: extract voice profile from essays → GPT-4o |
| `obsidian-vault/02-Scholarships/Active/.gitkeep` | Create | Missing directory |
| `obsidian-vault/02-Scholarships/Submitted/.gitkeep` | Create | Missing directory |
| `obsidian-vault/02-Scholarships/Won/.gitkeep` | Create | Missing directory |
| `obsidian-vault/03-VoiceProfile/voice-profile.json` | Create | Placeholder for voice profiler output |
| `obsidian-vault/04-System/daily-log.md` | Create | Missing system log file |
| `obsidian-vault/04-System/api-usage.md` | Create | Missing API usage tracker |
| `obsidian-vault/04-Templates/scholarship-template.md` | Modify | Add tier, effort, trust frontmatter fields |
| `dashboard/next.config.js` | Create | Enable `output: 'standalone'` for Docker build |
| `dashboard/Dockerfile` | Create | Multi-stage Docker build for dashboard |
| `docker-compose.yml` | Modify | Fix BROWSER_USE_URL (hardcode :8000), add model name env vars, add dashboard service |
| `QUICKSTART.md` | Modify | Fix browser-use health check port (8000→8001); add voice_profiler + route_to_tier workflow imports |

---

## Task 1: Add LangChain Dependencies to requirements.txt

**Files:**
- Modify: `browser-use/requirements.txt`

Browser-Use needs a LangChain LLM object. Without `langchain-google-genai` and `langchain-openai`, both the scraper (Browser-Use mode) and the submitter will crash on import.

- [ ] **Step 1: Update requirements.txt**

Replace the entire file with:

```
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
browser-use>=0.1.40
playwright>=1.49.0
psycopg2-binary>=2.9.9
httpx>=0.27.2
pydantic>=2.9.0
python-dotenv>=1.0.1
langchain-google-genai>=2.0.0
langchain-openai>=0.2.0
```

- [ ] **Step 2: Verify Dockerfile still works**

The Dockerfile runs `pip install -r requirements.txt` and then `playwright install chromium`. No changes needed there — the new packages will be picked up automatically on next `docker compose build`.

---

## Task 2: Rewrite browser-use/scraper.py

**Files:**
- Rewrite: `browser-use/scraper.py`

Two bugs to fix simultaneously:
1. The scraper ignores `scrape_method` in source configs entirely — it always does plain HTTP.
2. The AI cascade uses wrong model IDs and wrong OpenRouter default.

The new design: `run_scraper()` reads `config["scrape_method"]`. If `"browser_use"`, it uses a Browser-Use Agent powered by Gemini Flash-Lite (with local MLX fallback). If `"http"` (or missing), it uses the existing httpx + AI extraction path.

- [ ] **Step 1: Write the new scraper.py**

```python
# browser-use/scraper.py
import os
import json
import httpx


# ─── AI Cascade (used by HTTP scrape mode) ───────────────────────────────────

async def call_ai_cascade(prompt: str, max_tokens: int = 4096) -> str:
    """4-tier cascade: Gemini Flash-Lite → Gemini Flash → OpenRouter → Local MLX."""
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
    mlx_url = os.getenv(
        "MLX_MODEL_SERVER_URL",
        "http://host.docker.internal:8080/v1/chat/completions",
    )
    messages = [{"role": "user", "content": prompt}]

    # Tier 1: Gemini Flash-Lite (native generateContent API)
    if gemini_key:
        try:
            model = os.getenv("GEMINI_FLASH_LITE_MODEL", "gemini-2.5-flash-lite-preview")
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                if resp.status_code == 200:
                    return resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            pass

    # Tier 2: Gemini Flash
    if gemini_key:
        try:
            model = os.getenv("GEMINI_FLASH_MODEL", "gemini-2.5-flash-preview")
            async with httpx.AsyncClient(timeout=90) as client:
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                if resp.status_code == 200:
                    return resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            pass

    # Tier 3: OpenRouter (deepseek-r1:free per spec)
    if openrouter_key:
        try:
            async with httpx.AsyncClient(timeout=90) as client:
                resp = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={"Authorization": f"Bearer {openrouter_key}"},
                    json={
                        "model": os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-r1:free"),
                        "messages": messages,
                        "max_tokens": max_tokens,
                    },
                )
                if resp.status_code == 200:
                    return resp.json()["choices"][0]["message"]["content"]
        except Exception:
            pass

    # Tier 4: Local MLX (OpenAI-compatible)
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                mlx_url,
                json={
                    "model": os.getenv("MLX_MODEL_NAME", "mlx-community/phi-4-4bit"),
                    "messages": messages,
                    "max_tokens": max_tokens,
                },
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"]
    except Exception:
        pass

    return "[AI_UNAVAILABLE] All model tiers exhausted."


# ─── Shared JSON parser ───────────────────────────────────────────────────────

def _parse_ai_json(raw: str) -> list:
    """Strip markdown fences and parse a JSON array from AI output."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        # drop first line (```json or ```) and last line (```)
        inner = lines[1:]
        if inner and inner[-1].strip() == "```":
            inner = inner[:-1]
        cleaned = "\n".join(inner).strip()
    try:
        result = json.loads(cleaned)
        return result if isinstance(result, list) else []
    except Exception:
        return []


_EXTRACTION_PROMPT = """Extract scholarship listings from this webpage content.
{instructions}

Return ONLY a JSON array. Each element must have:
- title (string, required)
- amount (number in USD, or null)
- deadline (ISO date YYYY-MM-DD, or null)
- description (string, 2-3 sentences)
- eligibility (string, or null)
- essay_prompt (string if essay required, else null)
- word_limit (number if specified, else null)
- category (string, default "general")
- source_url (string, direct application URL)

Extract up to {max_items} scholarships. Return ONLY the JSON array, no markdown, no explanation.

Webpage content:
{content}"""


# ─── HTTP scrape mode (static HTML sites) ────────────────────────────────────

async def _http_scrape(config: dict, max_items: int) -> list:
    url = config.get("url", "")
    instructions = config.get(
        "scrape_instructions", "Extract all scholarship listings."
    )

    try:
        async with httpx.AsyncClient(
            timeout=30, follow_redirects=True, verify=False
        ) as client:
            resp = await client.get(
                url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36"
                    )
                },
            )
            if resp.status_code != 200:
                return []
            html = resp.text[:50000]
    except Exception:
        return []

    prompt = _EXTRACTION_PROMPT.format(
        instructions=instructions, max_items=max_items, content=html[:40000]
    )
    raw = await call_ai_cascade(prompt, max_tokens=4096)
    if "[AI_UNAVAILABLE]" in raw:
        return []

    items = _parse_ai_json(raw)
    for item in items:
        item["source"] = config.get("name", "unknown")
    return items[:max_items]


# ─── Browser-Use scrape mode (JS-heavy / login-walled sites) ─────────────────

def _build_browser_llm():
    """Return a LangChain LLM for Browser-Use. Gemini Flash-Lite preferred (spec §8.3)."""
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    if gemini_key:
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(
                model=os.getenv("GEMINI_FLASH_LITE_MODEL", "gemini-2.5-flash-lite-preview"),
                google_api_key=gemini_key,
                temperature=0,
            )
        except Exception:
            pass

    # Fallback: local MLX via OpenAI-compatible interface
    try:
        from langchain_openai import ChatOpenAI
        mlx_url = os.getenv(
            "MLX_MODEL_SERVER_URL",
            "http://host.docker.internal:8080/v1/chat/completions",
        )
        # ChatOpenAI base_url expects the /v1 prefix, not the full path
        base_url = mlx_url.replace("/chat/completions", "").rstrip("/") + "/"
        return ChatOpenAI(
            base_url=base_url,
            api_key="not-needed",
            model=os.getenv("MLX_MODEL_NAME", "mlx-community/phi-4-4bit"),
            timeout=120,
        )
    except Exception:
        pass

    return None


async def _browser_use_scrape(config: dict, max_items: int) -> list:
    """Use Browser-Use Agent to scrape a JS-rendered scholarship page."""
    llm = _build_browser_llm()
    if llm is None:
        # No LLM available, degrade gracefully to HTTP
        return await _http_scrape(config, max_items)

    from browser_use import Agent, Browser, BrowserConfig

    task = (
        f"Go to {config['url']}.\n\n"
        f"{config.get('scrape_instructions', 'Find all scholarship listings on this page.')}\n\n"
        f"For each scholarship collect: title, amount (USD number or null), deadline (YYYY-MM-DD or null), "
        f"description (2-3 sentences), eligibility, essay_prompt (or null), word_limit (number or null), "
        f"source_url (direct apply link).\n\n"
        f"Extract up to {max_items} scholarships. "
        f"Return ONLY a JSON array of objects. No markdown, no explanation — raw JSON only."
    )

    browser = Browser(config=BrowserConfig(headless=True, disable_security=False))
    agent = Agent(task=task, llm=llm, browser=browser, max_actions_per_step=10)

    items = []
    try:
        result = await agent.run(max_steps=25)

        raw = ""
        if hasattr(result, "final_result") and callable(result.final_result):
            raw = result.final_result() or ""
        elif hasattr(result, "final_result"):
            raw = str(result.final_result) or ""

        items = _parse_ai_json(raw)

        # Fallback: check last history entry if agent didn't produce clean JSON
        if not items and hasattr(result, "history") and result.history:
            last = result.history[-1]
            candidate = getattr(last, "result", None) or getattr(last, "content", None)
            if candidate:
                items = _parse_ai_json(str(candidate))

    except Exception:
        # Browser-Use failed — fall back to plain HTTP extraction
        items = await _http_scrape(config, max_items)
    finally:
        try:
            await browser.close()
        except Exception:
            pass

    for item in items:
        item["source"] = config.get("name", "unknown")
    return items[:max_items]


# ─── Public entry point ───────────────────────────────────────────────────────

async def run_scraper(config: dict, max_items: int = 20) -> list:
    """Route to browser_use or http based on source config scrape_method field."""
    method = config.get("scrape_method", "http")
    if method == "browser_use":
        return await _browser_use_scrape(config, max_items)
    return await _http_scrape(config, max_items)
```

---

## Task 3: Fix browser-use/submitter.py

**Files:**
- Rewrite: `browser-use/submitter.py`

Critical bug: `Agent(llm=None)` raises immediately. The spec says local Phi-4 is primary for form-fill (more reliable), Gemini Flash-Lite as fallback.

- [ ] **Step 1: Write the new submitter.py**

```python
# browser-use/submitter.py
import os
from datetime import datetime
from pathlib import Path


def _get_submitter_llm():
    """
    LLM for Browser-Use form submission.
    Per spec §8.3: local Phi-4 is primary (avoids burning cloud quota on submissions).
    Gemini Flash-Lite is the fallback if MLX is not running.
    Raises RuntimeError if neither is available.
    """
    # Primary: local MLX (OpenAI-compatible)
    mlx_url = os.getenv(
        "MLX_MODEL_SERVER_URL",
        "http://host.docker.internal:8080/v1/chat/completions",
    )
    base_url = mlx_url.replace("/chat/completions", "").rstrip("/") + "/"
    try:
        import httpx
        from langchain_openai import ChatOpenAI

        # Quick reachability check before committing to MLX
        with httpx.Client(timeout=3) as c:
            c.get(base_url + "models")

        return ChatOpenAI(
            base_url=base_url,
            api_key="not-needed",
            model=os.getenv("MLX_MODEL_NAME", "mlx-community/phi-4-4bit"),
            timeout=120,
        )
    except Exception:
        pass

    # Fallback: Gemini Flash-Lite
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    if gemini_key:
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=os.getenv("GEMINI_FLASH_LITE_MODEL", "gemini-2.5-flash-lite-preview"),
                google_api_key=gemini_key,
                temperature=0,
            )
        except Exception:
            pass

    raise RuntimeError(
        "No LLM available for Browser-Use submitter. "
        "Either start mlx_lm.server (./scripts/start-mlx.sh) or set GEMINI_API_KEY."
    )


async def run_submitter(
    submission_url: str, draft_content: str, scholarship_id: str
) -> dict:
    """Use Browser-Use to fill a scholarship form. Does NOT click final submit (safety)."""
    from browser_use import Agent, Browser, BrowserConfig

    headless = os.getenv("BROWSER_USE_HEADLESS", "true").lower() == "true"
    screenshot_dir = Path("/app/data/screenshots")
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    screenshot_path = screenshot_dir / f"{scholarship_id}_{timestamp}.png"

    task_prompt = (
        f"Navigate to {submission_url} and fill out the scholarship application form.\n\n"
        "Rules:\n"
        "1. Fill all required fields using the essay draft and profile data below.\n"
        "2. Do NOT fabricate any personal information. If a required field has no matching data, skip it and note it.\n"
        "3. Wait 2-8 seconds between each interaction (randomized).\n"
        "4. Take a screenshot of the fully filled form before the final submit button.\n"
        "5. Do NOT click the final submit button — stop at the review/confirmation page.\n"
        "6. Return a summary of fields filled and any fields that could not be completed.\n\n"
        f"Essay draft and profile data:\n{draft_content[:5000]}"
    )

    try:
        llm = _get_submitter_llm()
    except RuntimeError as e:
        return {
            "status": "failed",
            "error_message": str(e),
            "screenshot_path": None,
            "metadata": {},
        }

    browser = Browser(config=BrowserConfig(headless=headless))
    agent = Agent(task=task_prompt, llm=llm, browser=browser, max_actions_per_step=10)

    try:
        result = await agent.run(max_steps=30)

        # Screenshot final state
        saved_path = None
        try:
            page = await browser.get_current_page()
            await page.screenshot(path=str(screenshot_path))
            saved_path = str(screenshot_path)
        except Exception:
            pass

        await browser.close()

        return {
            "status": "submitted",
            "screenshot_path": saved_path,
            "metadata": {
                "steps_taken": len(result.history) if hasattr(result, "history") else 0,
                "final_url": submission_url,
            },
        }

    except Exception as e:
        try:
            await browser.close()
        except Exception:
            pass
        return {
            "status": "failed",
            "error_message": str(e),
            "screenshot_path": None,
            "metadata": {},
        }
```

---

## Task 4: Update Source Configs

**Files:**
- Modify: `source_configs/bold_org.json`
- Modify: `source_configs/fastweb.json`
- Modify: `source_configs/niche.json`
- Modify: `source_configs/scholarships360.json`
- Modify: `source_configs/ucsc_financial_aid.json`
- Create: `source_configs/ucsc_cs_dept.json`
- Create: `source_configs/scholarshipowl.json`
- Create: `source_configs/google_scholarship.json`
- Create: `source_configs/microsoft_scholarship.json`
- Create: `source_configs/palantir_scholarship.json`
- Create: `source_configs/swe_scholarships.json`

Add `scrape_method` to all existing configs. Create missing ones. Dynamic JS sites get `"browser_use"`, static HTML sites get `"http"`.

- [ ] **Step 1: Update existing source configs**

`source_configs/bold_org.json` (JS-rendered, needs browser):
```json
{
    "name": "bold_org",
    "url": "https://bold.org/scholarships/computer-science-scholarships/",
    "scrape_method": "browser_use",
    "scrape_instructions": "Extract all CS/STEM scholarship listings from Bold.org. Include title, amount, deadline, description, eligibility, and application URL. Filter for active scholarships only.",
    "schedule": "daily",
    "category": "cs_stem"
}
```

`source_configs/fastweb.json` (JS-rendered):
```json
{
    "name": "fastweb",
    "url": "https://www.fastweb.com/college-scholarships/scholarships-for-computer-science-majors",
    "scrape_method": "browser_use",
    "scrape_instructions": "Extract all computer science scholarship listings. Include title, amount, deadline, description, eligibility criteria, and application links.",
    "schedule": "daily",
    "category": "cs_stem"
}
```

`source_configs/niche.json` (JS-rendered):
```json
{
    "name": "niche",
    "url": "https://www.niche.com/colleges/scholarships/computer-science/",
    "scrape_method": "browser_use",
    "scrape_instructions": "Extract CS scholarship listings. Include title, amount, deadline, description, and eligibility. Include both merit and need-based scholarships.",
    "schedule": "daily",
    "category": "cs_stem"
}
```

`source_configs/scholarships360.json` (static HTML):
```json
{
    "name": "scholarships360",
    "url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
    "scrape_method": "http",
    "scrape_instructions": "Extract all CS and STEM scholarship listings. Include title, amount, deadline, description, eligibility, and any essay requirements. Focus on undergraduate scholarships.",
    "schedule": "daily",
    "category": "cs_stem"
}
```

`source_configs/ucsc_financial_aid.json` (static HTML):
```json
{
    "name": "ucsc_financial_aid",
    "url": "https://financialaid.ucsc.edu/scholarships",
    "scrape_method": "http",
    "scrape_instructions": "Extract all scholarship listings from UCSC Financial Aid. Include title, amount, deadline, eligibility requirements, and any essay prompts. Focus on CS and STEM scholarships.",
    "schedule": "daily",
    "category": "ucsc"
}
```

- [ ] **Step 2: Create new source configs**

`source_configs/ucsc_cs_dept.json`:
```json
{
    "name": "ucsc_cs_dept",
    "url": "https://engineering.ucsc.edu/students/scholarships",
    "scrape_method": "http",
    "scrape_instructions": "Extract all scholarship and award listings for CS/Engineering students at UCSC. Include title, amount, deadline, eligibility, and any essay requirements.",
    "schedule": "daily",
    "category": "ucsc"
}
```

`source_configs/scholarshipowl.json`:
```json
{
    "name": "scholarshipowl",
    "url": "https://scholarshipowl.com/scholarships/computer-science/",
    "scrape_method": "browser_use",
    "scrape_instructions": "Extract all computer science scholarship listings. Focus on no-essay and rolling-draw scholarships. Include title, amount, deadline, description, eligibility, and application URL.",
    "schedule": "daily",
    "category": "cs_stem"
}
```

`source_configs/google_scholarship.json`:
```json
{
    "name": "google_scholarship",
    "url": "https://buildyourfuture.withgoogle.com/scholarships",
    "scrape_method": "http",
    "scrape_instructions": "Extract all Google scholarship programs listed. Include title, amount ($10,000 typical), eligibility, deadline, and application URL.",
    "schedule": "weekly",
    "category": "stem_corporate"
}
```

`source_configs/microsoft_scholarship.json`:
```json
{
    "name": "microsoft_scholarship",
    "url": "https://www.microsoft.com/en-us/diversity/programs/microsoftscholarship",
    "scrape_method": "http",
    "scrape_instructions": "Extract Microsoft scholarship programs. Include title, amount ($5,000 typical), eligibility requirements (CS/STEM focus), deadline, and application link.",
    "schedule": "weekly",
    "category": "stem_corporate"
}
```

`source_configs/palantir_scholarship.json`:
```json
{
    "name": "palantir_scholarship",
    "url": "https://www.palantir.com/students/scholarship/",
    "scrape_method": "http",
    "scrape_instructions": "Extract Palantir scholarship programs. Include title, amount ($7,000 typical), eligibility (underrepresented in tech), deadline, and application URL.",
    "schedule": "weekly",
    "category": "stem_corporate"
}
```

`source_configs/swe_scholarships.json`:
```json
{
    "name": "swe_scholarships",
    "url": "https://scholarships.swe.org",
    "scrape_method": "browser_use",
    "scrape_instructions": "Extract Society of Women Engineers scholarship listings. Include title, amount ($1,000-$15,000 range), eligibility (STEM students), deadline, and application URL.",
    "schedule": "weekly",
    "category": "stem_organization"
}
```

---

## Task 5: Fix .env.example

**Files:**
- Modify: `.env.example`

Three bugs: OBSIDIAN_API_URL uses https + wrong port; OPENROUTER_MODEL uses wrong default; missing OPENAI_API_KEY for voice_profiler.

- [ ] **Step 1: Fix lines 27, 33, 50–51, and add OPENAI_API_KEY**

Change line 27: `GEMINI_FLASH_LITE_MODEL=gemini-2.0-flash-lite` → `GEMINI_FLASH_LITE_MODEL=gemini-2.5-flash-lite-preview`

Change line 28: `GEMINI_FLASH_MODEL=gemini-2.5-flash` → `GEMINI_FLASH_MODEL=gemini-2.5-flash-preview`

Change line 33: `OPENROUTER_MODEL=google/gemini-2.0-flash-001` → `OPENROUTER_MODEL=deepseek/deepseek-r1:free`

Change line 50: `OBSIDIAN_API_URL=https://host.docker.internal:27124` → `OBSIDIAN_API_URL=http://host.docker.internal:27123`

After line 51 (`OBSIDIAN_API_KEY=...`), add:
```
OBSIDIAN_VAULT_PATH=/obsidian-vault
```

After the AI Providers section, add:
```
# OpenAI (for voice_profiler workflow — uses GPT-4o one-time to extract writing voice)
# Get key at: https://platform.openai.com/api-keys
OPENAI_API_KEY=your_openai_api_key_here
```

The full corrected `.env.example`:
```
# ============================================================
# ScoutScholar v3.0 — Environment Configuration
# ============================================================
# Copy this file to .env and fill in your real values.
# The system starts in safe/dev mode when keys are missing.
# Services that need credentials will log warnings, not crash.

# ─── PostgreSQL ──────────────────────────────────────────────
POSTGRES_USER=scoutscholar
POSTGRES_PASSWORD=scoutscholar_dev_change_me
POSTGRES_DB=scoutscholar
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
DATABASE_URL=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@${POSTGRES_HOST}:${POSTGRES_PORT}/${POSTGRES_DB}

# ─── n8n ─────────────────────────────────────────────────────
N8N_PORT=5678
N8N_ENCRYPTION_KEY=change_me_to_random_32_char_string
N8N_BASIC_AUTH_ACTIVE=true
N8N_BASIC_AUTH_USER=admin
N8N_BASIC_AUTH_PASSWORD=change_me

# ─── AI Providers ────────────────────────────────────────────
# Gemini (Google AI Studio — free tier, no card needed)
# Get key at: https://aistudio.google.com/apikey
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_FLASH_LITE_MODEL=gemini-2.5-flash-lite-preview
GEMINI_FLASH_MODEL=gemini-2.5-flash-preview

# OpenRouter (emergency overflow — 50 req/day free tier)
# Get key at: https://openrouter.ai/keys
OPENROUTER_API_KEY=your_openrouter_api_key_here
OPENROUTER_MODEL=deepseek/deepseek-r1:free

# OpenAI (GPT-4o — used once by voice_profiler workflow, then optional)
# Get key at: https://platform.openai.com/api-keys
OPENAI_API_KEY=your_openai_api_key_here

# Local MLX model (runs on host outside Docker, port 8080)
MLX_MODEL_SERVER_URL=http://host.docker.internal:8080/v1/chat/completions
MLX_MODEL_NAME=mlx-community/phi-4-4bit
MLX_PORT=8080

# ─── Browser-Use Service ────────────────────────────────────
BROWSER_USE_PORT=8001
BROWSER_USE_HEADLESS=true

# ─── Dashboard ───────────────────────────────────────────────
DASHBOARD_PORT=3001

# ─── Obsidian Local REST API ─────────────────────────────────
# Enable: Obsidian → Settings → Community Plugins → "Local REST API"
# After enabling, copy the API key from plugin settings.
# IMPORTANT: use http (not https) and port 27123
OBSIDIAN_API_URL=http://host.docker.internal:27123
OBSIDIAN_API_KEY=your_obsidian_rest_api_key_here
OBSIDIAN_VAULT_PATH=/obsidian-vault

# ─── Application Settings ───────────────────────────────────
MAX_DAILY_SUBMISSIONS=8
MIN_SUBMISSION_GAP_HOURS=4
AUTO_SUBMIT_ENABLED=false

# ─── Profile ─────────────────────────────────────────────────
PROFILE_SUMMARY_PATH=obsidian-vault/00-Profile/profile-summary.md
```

---

## Task 6: Fix obsidian_watcher.json

**Files:**
- Rewrite: `n8n-workflows/obsidian_watcher.json`

Two bugs: interval is 30 min (spec says 10 min); all Obsidian URLs use `https://host.docker.internal:27124` (should be `http://host.docker.internal:27123`).

- [ ] **Step 1: Write the corrected obsidian_watcher.json**

```json
{
  "name": "obsidian_watcher",
  "nodes": [
    {
      "id": "schedule-trigger",
      "name": "Schedule Trigger",
      "type": "n8n-nodes-base.scheduleTrigger",
      "position": [250, 300],
      "parameters": {
        "rule": {
          "interval": [{ "field": "cronExpression", "expression": "*/10 * * * *" }]
        }
      },
      "typeVersion": 1
    },
    {
      "id": "check-obsidian",
      "name": "Check Obsidian for Approved",
      "type": "n8n-nodes-base.httpRequest",
      "position": [450, 300],
      "parameters": {
        "method": "GET",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/02-Scholarships/Active/' }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" }
          ]
        },
        "options": { "timeout": 15000 }
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "parse-notes",
      "name": "Parse Approved Notes",
      "type": "n8n-nodes-base.code",
      "position": [650, 300],
      "parameters": {
        "jsCode": "const input = $input.all();\nif (!input.length || !input[0].json) {\n  return [{ json: { approved: false, message: 'Obsidian API unavailable' } }];\n}\nconst data = input[0].json;\nconst files = data.files || (Array.isArray(data) ? data : []);\nif (!files.length) {\n  return [{ json: { approved: false, message: 'No files in Active folder' } }];\n}\n// Return all files — extract-frontmatter step filters for status: APPROVED\nreturn files.map(f => ({ json: { filename: typeof f === 'string' ? f : (f.path || f.name || ''), approved: true } }));"
      },
      "typeVersion": 2
    },
    {
      "id": "has-approved",
      "name": "Has Files?",
      "type": "n8n-nodes-base.if",
      "position": [850, 300],
      "parameters": {
        "conditions": {
          "boolean": [{ "value1": "={{ $json.approved }}", "value2": true }]
        }
      },
      "typeVersion": 1
    },
    {
      "id": "read-note",
      "name": "Read Note Content",
      "type": "n8n-nodes-base.httpRequest",
      "position": [1050, 200],
      "parameters": {
        "method": "GET",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/02-Scholarships/Active/' + encodeURIComponent($json.filename) }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" }
          ]
        }
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "extract-frontmatter",
      "name": "Extract Frontmatter — Filter APPROVED",
      "type": "n8n-nodes-base.code",
      "position": [1250, 200],
      "parameters": {
        "jsCode": "const content = $input.all()[0].json.content || $input.all()[0].json || '';\nconst text = typeof content === 'string' ? content : JSON.stringify(content);\nconst fmMatch = text.match(/^---\\n([\\s\\S]*?)\\n---/);\nif (!fmMatch) return [];\nconst fm = {};\nfor (const line of fmMatch[1].split('\\n')) {\n  const [k, ...vParts] = line.split(':');\n  if (k && vParts.length) fm[k.trim()] = vParts.join(':').trim();\n}\n// Only pass through notes explicitly marked APPROVED by the user\nif (fm.status !== 'APPROVED') return [];\nconst draftMatch = text.match(/## Draft\\n([\\s\\S]*?)(?=\\n##|$)/);\nconst draftContent = draftMatch ? draftMatch[1].trim() : '';\nreturn [{ json: { ...fm, draft_content: draftContent, filename: $('Parse Approved Notes').item.json.filename } }];"
      },
      "typeVersion": 2
    },
    {
      "id": "check-auto-submit",
      "name": "Auto-Submit Enabled?",
      "type": "n8n-nodes-base.if",
      "position": [1450, 200],
      "parameters": {
        "conditions": {
          "string": [{ "value1": "={{ $env.AUTO_SUBMIT_ENABLED }}", "value2": "true" }]
        }
      },
      "typeVersion": 1
    },
    {
      "id": "call-submit",
      "name": "Call Browser-Use Submit",
      "type": "n8n-nodes-base.httpRequest",
      "position": [1650, 100],
      "parameters": {
        "method": "POST",
        "url": "=http://browser-use:8000/submit",
        "sendBody": true,
        "bodyParameters": {
          "parameters": [
            { "name": "scholarship_id", "value": "={{ $json.id || '' }}" },
            { "name": "draft_content", "value": "={{ $json.draft_content }}" },
            { "name": "submission_url", "value": "={{ $json.source_url || '' }}" }
          ]
        },
        "options": { "timeout": 300000 }
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "mark-submitted",
      "name": "Update Note Status to Submitted",
      "type": "n8n-nodes-base.httpRequest",
      "position": [1850, 100],
      "parameters": {
        "method": "PATCH",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/02-Scholarships/Active/' + encodeURIComponent($('Extract Frontmatter — Filter APPROVED').item.json.filename) }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" },
            { "name": "Content-Type", "value": "application/json" }
          ]
        },
        "sendBody": true,
        "body": "={ \"status\": \"submitted\" }"
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "log-approved-manual",
      "name": "Log — Auto-Submit Disabled",
      "type": "n8n-nodes-base.set",
      "position": [1650, 300],
      "parameters": {
        "values": {
          "string": [
            { "name": "message", "value": "={{ 'APPROVED but auto-submit disabled: ' + $json.filename + ' | Set AUTO_SUBMIT_ENABLED=true to enable.' }}" }
          ]
        }
      },
      "typeVersion": 2
    },
    {
      "id": "no-approved",
      "name": "No Approved Notes",
      "type": "n8n-nodes-base.noOp",
      "position": [1050, 400],
      "parameters": {},
      "typeVersion": 1
    }
  ],
  "connections": {
    "Schedule Trigger": { "main": [[{ "node": "Check Obsidian for Approved", "type": "main", "index": 0 }]] },
    "Check Obsidian for Approved": { "main": [[{ "node": "Parse Approved Notes", "type": "main", "index": 0 }]] },
    "Parse Approved Notes": { "main": [[{ "node": "Has Files?", "type": "main", "index": 0 }]] },
    "Has Files?": {
      "main": [
        [{ "node": "Read Note Content", "type": "main", "index": 0 }],
        [{ "node": "No Approved Notes", "type": "main", "index": 0 }]
      ]
    },
    "Read Note Content": { "main": [[{ "node": "Extract Frontmatter — Filter APPROVED", "type": "main", "index": 0 }]] },
    "Extract Frontmatter — Filter APPROVED": { "main": [[{ "node": "Auto-Submit Enabled?", "type": "main", "index": 0 }]] },
    "Auto-Submit Enabled?": {
      "main": [
        [{ "node": "Call Browser-Use Submit", "type": "main", "index": 0 }],
        [{ "node": "Log — Auto-Submit Disabled", "type": "main", "index": 0 }]
      ]
    },
    "Call Browser-Use Submit": { "main": [[{ "node": "Update Note Status to Submitted", "type": "main", "index": 0 }]] }
  },
  "settings": { "executionOrder": "v1" },
  "staticData": null,
  "tags": [{ "name": "scoutscholar" }]
}
```

---

## Task 7: Update daily_discovery.json

**Files:**
- Rewrite: `n8n-workflows/daily_discovery.json`

Two gaps: source list only has 3 of 7+ required sources; no Obsidian note creation after INSERT.

The Obsidian note creation step works by querying Postgres for rows inserted in the last 3 minutes for this source (gives us the full scholarship data), then PUTting a note to the Obsidian REST API for each.

- [ ] **Step 1: Write the updated daily_discovery.json**

```json
{
  "name": "daily_discovery",
  "nodes": [
    {
      "id": "schedule-trigger",
      "name": "Schedule Trigger",
      "type": "n8n-nodes-base.scheduleTrigger",
      "position": [250, 300],
      "parameters": {
        "rule": {
          "interval": [{ "field": "cronExpression", "expression": "0 6 * * *" }]
        }
      },
      "typeVersion": 1
    },
    {
      "id": "get-sources",
      "name": "Get Daily Sources",
      "type": "n8n-nodes-base.set",
      "position": [450, 300],
      "parameters": {
        "values": {
          "string": [
            {
              "name": "sources",
              "value": "={{ ['ucsc_financial_aid', 'ucsc_cs_dept', 'bold_org', 'fastweb', 'scholarships360', 'niche', 'scholarshipowl'] }}"
            }
          ]
        }
      },
      "typeVersion": 2
    },
    {
      "id": "split-sources",
      "name": "Split Sources",
      "type": "n8n-nodes-base.splitOut",
      "position": [650, 300],
      "parameters": {
        "fieldToSplitOut": "sources"
      },
      "typeVersion": 1
    },
    {
      "id": "call-scraper",
      "name": "Call Browser-Use Scraper",
      "type": "n8n-nodes-base.httpRequest",
      "position": [850, 300],
      "parameters": {
        "method": "POST",
        "url": "=http://browser-use:8000/scrape",
        "sendBody": true,
        "bodyParameters": {
          "parameters": [
            { "name": "source", "value": "={{ $json.sources }}" },
            { "name": "max_items", "value": "25" }
          ]
        },
        "options": { "timeout": 180000 }
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "log-results",
      "name": "Log Scrape Results",
      "type": "n8n-nodes-base.set",
      "position": [1050, 300],
      "parameters": {
        "values": {
          "string": [
            { "name": "source", "value": "={{ $json.source }}" },
            { "name": "log_message", "value": "={{ 'Source: ' + $json.source + ' | Found: ' + $json.total_found + ' | New: ' + $json.new }}" }
          ]
        }
      },
      "typeVersion": 2
    },
    {
      "id": "fetch-new-for-obsidian",
      "name": "Fetch Newly Inserted Scholarships",
      "type": "n8n-nodes-base.postgres",
      "position": [1250, 300],
      "parameters": {
        "operation": "executeQuery",
        "query": "=SELECT id, title, amount, deadline, source, source_url, description, eligibility, essay_prompt FROM scholarships WHERE source = '{{ $json.source }}' AND created_at > NOW() - INTERVAL '3 minutes' ORDER BY created_at DESC LIMIT 25"
      },
      "credentials": { "postgres": { "id": "scoutscholar-pg" } },
      "typeVersion": 2
    },
    {
      "id": "split-new-scholarships",
      "name": "Split New Scholarships",
      "type": "n8n-nodes-base.splitInBatches",
      "position": [1450, 300],
      "parameters": {
        "batchSize": 1,
        "options": {}
      },
      "typeVersion": 3
    },
    {
      "id": "create-obsidian-note",
      "name": "Create Obsidian Note",
      "type": "n8n-nodes-base.httpRequest",
      "position": [1650, 300],
      "parameters": {
        "method": "PUT",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/02-Scholarships/Active/' + $json.title.replace(/[^a-zA-Z0-9 ]/g, '').replace(/ +/g, '_').slice(0, 60) + '.md' }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" },
            { "name": "Content-Type", "value": "text/markdown" }
          ]
        },
        "sendBody": true,
        "body": "={{ '---\\nid: ' + $json.id + '\\nstatus: discovered\\ntier: \\nscore: \\neffort: \\ntrust: \\ndeadline: ' + ($json.deadline || '') + '\\namount: ' + ($json.amount || '') + '\\nsource_url: \"' + ($json.source_url || '') + '\"\\n---\\n\\n# ' + $json.title + '\\n\\n**Source:** ' + $json.source + '  |  **Deadline:** ' + ($json.deadline || 'TBD') + '  |  **Amount:** $' + ($json.amount || 'varies') + '\\n\\n## Description\\n' + ($json.description || 'See source URL') + '\\n\\n## Eligibility\\n' + ($json.eligibility || 'See source URL') + '\\n\\n## Essay Prompt\\n' + ($json.essay_prompt || 'None required') + '\\n\\n## AI Draft Essay\\n_Draft will appear here after the pipeline generates it._\\n\\n## Pre-filled Form Fields\\n```json\\n{}\\n```\\n\\n## Your Notes\\n> Edit the draft above. When ready: change `status: discovered` to `status: APPROVED`\\n> n8n obsidian_watcher polls every 10 minutes and auto-submits when it sees APPROVED.' }}"
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    }
  ],
  "connections": {
    "Schedule Trigger": { "main": [[{ "node": "Get Daily Sources", "type": "main", "index": 0 }]] },
    "Get Daily Sources": { "main": [[{ "node": "Split Sources", "type": "main", "index": 0 }]] },
    "Split Sources": { "main": [[{ "node": "Call Browser-Use Scraper", "type": "main", "index": 0 }]] },
    "Call Browser-Use Scraper": { "main": [[{ "node": "Log Scrape Results", "type": "main", "index": 0 }]] },
    "Log Scrape Results": { "main": [[{ "node": "Fetch Newly Inserted Scholarships", "type": "main", "index": 0 }]] },
    "Fetch Newly Inserted Scholarships": { "main": [[{ "node": "Split New Scholarships", "type": "main", "index": 0 }]] },
    "Split New Scholarships": { "main": [[{ "node": "Create Obsidian Note", "type": "main", "index": 0 }]] }
  },
  "settings": { "executionOrder": "v1" },
  "staticData": null,
  "tags": [{ "name": "scoutscholar" }]
}
```

---

## Task 8: Fix score_new.json — OpenRouter Model

**Files:**
- Modify: `n8n-workflows/score_new.json`

The OpenRouter node hard-codes `google/gemini-2.0-flash-001` as its default model. Per spec, Tier 3 is `deepseek/deepseek-r1:free`. Change the default in the model parameter.

- [ ] **Step 1: Update the OpenRouter node default model**

In `score_new.json`, find the node `"id": "ai-openrouter"` and change:
```json
{ "name": "model", "value": "={{ $env.OPENROUTER_MODEL || 'google/gemini-2.0-flash-001' }}" }
```
To:
```json
{ "name": "model", "value": "={{ $env.OPENROUTER_MODEL || 'deepseek/deepseek-r1:free' }}" }
```

Also fix the Gemini model defaults while in the file. In `"id": "ai-gemini-lite"` change:
```json
"url": "=https://generativelanguage.googleapis.com/v1beta/models/{{ $env.GEMINI_FLASH_LITE_MODEL || 'gemini-2.0-flash-lite' }}:generateContent?key={{ $env.GEMINI_API_KEY }}"
```
To:
```json
"url": "=https://generativelanguage.googleapis.com/v1beta/models/{{ $env.GEMINI_FLASH_LITE_MODEL || 'gemini-2.5-flash-lite-preview' }}:generateContent?key={{ $env.GEMINI_API_KEY }}"
```

In `"id": "ai-gemini-flash"` change:
```json
"url": "=https://generativelanguage.googleapis.com/v1beta/models/{{ $env.GEMINI_FLASH_MODEL || 'gemini-2.5-flash' }}:generateContent?key={{ $env.GEMINI_API_KEY }}"
```
To:
```json
"url": "=https://generativelanguage.googleapis.com/v1beta/models/{{ $env.GEMINI_FLASH_MODEL || 'gemini-2.5-flash-preview' }}:generateContent?key={{ $env.GEMINI_API_KEY }}"
```

---

## Task 9: Fix draft_queue.json — Obsidian URL

**Files:**
- Modify: `n8n-workflows/draft_queue.json`

The `write-obsidian` node uses `https://host.docker.internal:27124` as fallback. Fix to `http://host.docker.internal:27123`.

- [ ] **Step 1: Update the write-obsidian node URL**

In `draft_queue.json`, find node `"id": "write-obsidian"` and change:
```json
"url": "={{ $env.OBSIDIAN_API_URL || 'https://host.docker.internal:27124' }}/vault/02-Scholarships/Active/..."
```
To:
```json
"url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/02-Scholarships/Active/' + $json.title.replace(/[^a-zA-Z0-9]/g, '_') + '.md' }}"
```

Also update the draft note body to include `tier`, `effort`, and `trust` frontmatter fields per spec §6.3. Change the body value to:

```
={{ '---\nid: ' + $json.id + '\nstatus: draft_ready\ntier: draft\nscore: ' + ($json.score || '') + '\neffort: \ntrust: \namount: ' + ($json.amount || '') + '\ndeadline: ' + ($json.deadline || '') + '\nsource_url: \"' + ($json.source_url || '') + '\"\nsource: scoutscholar\n---\n\n# ' + $json.title + '\n\n## Essay Prompt\n' + ($json.essay_prompt || 'N/A') + '\n\n## AI Draft Essay\n' + $json.draft_content + '\n\n## Your Notes\n> Edit the draft above. When ready: change `status: draft_ready` to `status: APPROVED`\n> n8n obsidian_watcher polls every 10 minutes and auto-submits when it sees APPROVED.' }}
```

---

## Task 10: Create route_to_tier.json

**Files:**
- Create: `n8n-workflows/route_to_tier.json`

This workflow runs after `score_new` (7 AM cron). It reads scored scholarships and:
- Archives low-scorers (< 50): sets status = 'expired'
- No-essay high-scorers (score ≥ 75, no essay_prompt): sets status = 'draft_ready' directly (can auto-submit as-is)
- Others: leaves as 'scored' for draft_queue to handle

- [ ] **Step 1: Create route_to_tier.json**

```json
{
  "name": "route_to_tier",
  "nodes": [
    {
      "id": "schedule-trigger",
      "name": "Schedule Trigger",
      "type": "n8n-nodes-base.scheduleTrigger",
      "position": [250, 300],
      "parameters": {
        "rule": {
          "interval": [{ "field": "cronExpression", "expression": "0 7 * * *" }]
        }
      },
      "typeVersion": 1
    },
    {
      "id": "fetch-scored",
      "name": "Fetch Scored Scholarships",
      "type": "n8n-nodes-base.postgres",
      "position": [450, 300],
      "parameters": {
        "operation": "executeQuery",
        "query": "SELECT id, title, score, essay_prompt, amount FROM scholarships WHERE status = 'scored' ORDER BY score DESC LIMIT 50"
      },
      "credentials": { "postgres": { "id": "scoutscholar-pg" } },
      "typeVersion": 2
    },
    {
      "id": "route-logic",
      "name": "Apply Routing Logic",
      "type": "n8n-nodes-base.code",
      "position": [650, 300],
      "parameters": {
        "jsCode": "const items = $input.all();\nconst archive = [];\nconst noEssayReady = [];\nconst forDraft = [];\n\nfor (const item of items) {\n  const s = item.json;\n  const score = parseFloat(s.score) || 0;\n  const hasEssay = s.essay_prompt && s.essay_prompt.trim().length > 10;\n  \n  if (score < 50) {\n    archive.push(s.id);\n  } else if (score >= 75 && !hasEssay) {\n    noEssayReady.push(s.id);\n  } else {\n    forDraft.push(s.id); // draft_queue will handle these\n  }\n}\n\nreturn [{ json: { archive, noEssayReady, forDraft, total: items.length } }];"
      },
      "typeVersion": 2
    },
    {
      "id": "archive-low-scores",
      "name": "Archive Low-Score Scholarships",
      "type": "n8n-nodes-base.postgres",
      "position": [850, 200],
      "parameters": {
        "operation": "executeQuery",
        "query": "=UPDATE scholarships SET status = 'expired', updated_at = NOW() WHERE id = ANY(ARRAY[{{ $json.archive.map(id => \"'\" + id + \"'\").join(',') }}]::uuid[]) AND array_length(ARRAY[{{ $json.archive.map(id => \"'\" + id + \"'\").join(',') }}]::uuid[], 1) > 0"
      },
      "credentials": { "postgres": { "id": "scoutscholar-pg" } },
      "typeVersion": 2,
      "onError": "continueRegularOutput"
    },
    {
      "id": "mark-no-essay-ready",
      "name": "Mark No-Essay Scholarships as Draft-Ready",
      "type": "n8n-nodes-base.postgres",
      "position": [850, 400],
      "parameters": {
        "operation": "executeQuery",
        "query": "=UPDATE scholarships SET status = 'draft_ready', updated_at = NOW() WHERE id = ANY(ARRAY[{{ $json.noEssayReady.map(id => \"'\" + id + \"'\").join(',') }}]::uuid[]) AND array_length(ARRAY[{{ $json.noEssayReady.map(id => \"'\" + id + \"'\").join(',') }}]::uuid[], 1) > 0"
      },
      "credentials": { "postgres": { "id": "scoutscholar-pg" } },
      "typeVersion": 2,
      "onError": "continueRegularOutput"
    },
    {
      "id": "log-routing",
      "name": "Log Routing Results",
      "type": "n8n-nodes-base.set",
      "position": [1050, 300],
      "parameters": {
        "values": {
          "string": [
            { "name": "summary", "value": "={{ 'Routed ' + $json.total + ' scholarships — Archived: ' + $json.archive.length + ' | No-essay ready: ' + $json.noEssayReady.length + ' | For drafting: ' + $json.forDraft.length }}" }
          ]
        }
      },
      "typeVersion": 2
    }
  ],
  "connections": {
    "Schedule Trigger": { "main": [[{ "node": "Fetch Scored Scholarships", "type": "main", "index": 0 }]] },
    "Fetch Scored Scholarships": { "main": [[{ "node": "Apply Routing Logic", "type": "main", "index": 0 }]] },
    "Apply Routing Logic": {
      "main": [[
        { "node": "Archive Low-Score Scholarships", "type": "main", "index": 0 },
        { "node": "Mark No-Essay Scholarships as Draft-Ready", "type": "main", "index": 0 }
      ]]
    },
    "Archive Low-Score Scholarships": { "main": [[{ "node": "Log Routing Results", "type": "main", "index": 0 }]] }
  },
  "settings": { "executionOrder": "v1" },
  "staticData": null,
  "tags": [{ "name": "scoutscholar" }]
}
```

---

## Task 11: Create deadline_monitor.json

**Files:**
- Create: `n8n-workflows/deadline_monitor.json`

Runs every 6 hours. Queries PostgreSQL for active scholarships with deadline < 7 days. Writes a reminder block to Obsidian `04-System/daily-log.md`.

- [ ] **Step 1: Create deadline_monitor.json**

```json
{
  "name": "deadline_monitor",
  "nodes": [
    {
      "id": "schedule-trigger",
      "name": "Schedule Trigger",
      "type": "n8n-nodes-base.scheduleTrigger",
      "position": [250, 300],
      "parameters": {
        "rule": {
          "interval": [{ "field": "cronExpression", "expression": "0 */6 * * *" }]
        }
      },
      "typeVersion": 1
    },
    {
      "id": "query-deadlines",
      "name": "Query Upcoming Deadlines",
      "type": "n8n-nodes-base.postgres",
      "position": [450, 300],
      "parameters": {
        "operation": "executeQuery",
        "query": "SELECT title, amount, deadline, status, source_url FROM scholarships WHERE deadline BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '7 days' AND status NOT IN ('submitted','awarded','rejected','expired') ORDER BY deadline ASC"
      },
      "credentials": { "postgres": { "id": "scoutscholar-pg" } },
      "typeVersion": 2
    },
    {
      "id": "has-deadlines",
      "name": "Any Upcoming?",
      "type": "n8n-nodes-base.if",
      "position": [650, 300],
      "parameters": {
        "conditions": {
          "number": [{ "value1": "={{ $json.title }}", "operation": "isNotEmpty" }]
        }
      },
      "typeVersion": 1
    },
    {
      "id": "build-alert",
      "name": "Build Alert Text",
      "type": "n8n-nodes-base.code",
      "position": [850, 200],
      "parameters": {
        "jsCode": "const items = $input.all();\nconst lines = items.map(i => {\n  const s = i.json;\n  const days = Math.ceil((new Date(s.deadline) - new Date()) / 86400000);\n  return `- **${s.title}** — $${s.amount || 'varies'} — Deadline: ${s.deadline} (${days}d) — Status: ${s.status}`;\n});\nconst block = `\\n## ⚠️ Deadline Alert — ${new Date().toISOString().split('T')[0]}\\n${lines.join('\\n')}\\n`;\nreturn [{ json: { alert_text: block, count: items.length } }];"
      },
      "typeVersion": 2
    },
    {
      "id": "append-to-log",
      "name": "Append to Daily Log",
      "type": "n8n-nodes-base.httpRequest",
      "position": [1050, 200],
      "parameters": {
        "method": "POST",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/04-System/daily-log.md' }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" },
            { "name": "Content-Type", "value": "text/markdown" }
          ]
        },
        "sendBody": true,
        "body": "={{ $json.alert_text }}"
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "no-deadlines",
      "name": "No Upcoming Deadlines",
      "type": "n8n-nodes-base.noOp",
      "position": [850, 400],
      "parameters": {},
      "typeVersion": 1
    }
  ],
  "connections": {
    "Schedule Trigger": { "main": [[{ "node": "Query Upcoming Deadlines", "type": "main", "index": 0 }]] },
    "Query Upcoming Deadlines": { "main": [[{ "node": "Any Upcoming?", "type": "main", "index": 0 }]] },
    "Any Upcoming?": {
      "main": [
        [{ "node": "Build Alert Text", "type": "main", "index": 0 }],
        [{ "node": "No Upcoming Deadlines", "type": "main", "index": 0 }]
      ]
    },
    "Build Alert Text": { "main": [[{ "node": "Append to Daily Log", "type": "main", "index": 0 }]] }
  },
  "settings": { "executionOrder": "v1" },
  "staticData": null,
  "tags": [{ "name": "scoutscholar" }]
}
```

---

## Task 12: Create weekly_digest.json

**Files:**
- Create: `n8n-workflows/weekly_digest.json`

Runs Sunday 9 AM. Writes a stats summary to `04-System/daily-log.md`.

- [ ] **Step 1: Create weekly_digest.json**

```json
{
  "name": "weekly_digest",
  "nodes": [
    {
      "id": "schedule-trigger",
      "name": "Schedule Trigger",
      "type": "n8n-nodes-base.scheduleTrigger",
      "position": [250, 300],
      "parameters": {
        "rule": {
          "interval": [{ "field": "cronExpression", "expression": "0 9 * * 0" }]
        }
      },
      "typeVersion": 1
    },
    {
      "id": "query-stats",
      "name": "Query Weekly Stats",
      "type": "n8n-nodes-base.postgres",
      "position": [450, 300],
      "parameters": {
        "operation": "executeQuery",
        "query": "SELECT status, COUNT(*) as count, COALESCE(SUM(amount), 0) as total_amount FROM scholarships WHERE created_at >= NOW() - INTERVAL '7 days' GROUP BY status ORDER BY count DESC"
      },
      "credentials": { "postgres": { "id": "scoutscholar-pg" } },
      "typeVersion": 2
    },
    {
      "id": "query-total",
      "name": "Query All-Time Totals",
      "type": "n8n-nodes-base.postgres",
      "position": [450, 500],
      "parameters": {
        "operation": "executeQuery",
        "query": "SELECT COUNT(*) as total, COUNT(*) FILTER (WHERE status = 'submitted') as submitted, COUNT(*) FILTER (WHERE status = 'awarded') as won, COALESCE(SUM(amount) FILTER (WHERE status = 'awarded'), 0) as won_amount FROM scholarships"
      },
      "credentials": { "postgres": { "id": "scoutscholar-pg" } },
      "typeVersion": 2
    },
    {
      "id": "build-digest",
      "name": "Build Weekly Digest",
      "type": "n8n-nodes-base.code",
      "position": [650, 400],
      "parameters": {
        "jsCode": "const weekStats = $('Query Weekly Stats').all();\nconst totals = $('Query All-Time Totals').all()[0].json;\nconst today = new Date().toISOString().split('T')[0];\n\nconst weekLines = weekStats.map(i => `  - ${i.json.status}: ${i.json.count} ($${i.json.total_amount})`).join('\\n');\n\nconst digest = `\\n## 📊 Weekly Digest — ${today}\\n\\n**This week's pipeline activity:**\\n${weekLines}\\n\\n**All-time totals:**\\n  - Total found: ${totals.total}\\n  - Submitted: ${totals.submitted}\\n  - Won: ${totals.won} (total awarded: $${totals.won_amount})\\n`;\n\nreturn [{ json: { digest } }];"
      },
      "typeVersion": 2
    },
    {
      "id": "write-digest",
      "name": "Write to Daily Log",
      "type": "n8n-nodes-base.httpRequest",
      "position": [850, 400],
      "parameters": {
        "method": "POST",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/04-System/daily-log.md' }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" },
            { "name": "Content-Type", "value": "text/markdown" }
          ]
        },
        "sendBody": true,
        "body": "={{ $json.digest }}"
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    }
  ],
  "connections": {
    "Schedule Trigger": {
      "main": [[
        { "node": "Query Weekly Stats", "type": "main", "index": 0 },
        { "node": "Query All-Time Totals", "type": "main", "index": 0 }
      ]]
    },
    "Query Weekly Stats": { "main": [[{ "node": "Build Weekly Digest", "type": "main", "index": 0 }]] },
    "Query All-Time Totals": { "main": [[{ "node": "Build Weekly Digest", "type": "main", "index": 0 }]] },
    "Build Weekly Digest": { "main": [[{ "node": "Write to Daily Log", "type": "main", "index": 0 }]] }
  },
  "settings": { "executionOrder": "v1" },
  "staticData": null,
  "tags": [{ "name": "scoutscholar" }]
}
```

---

## Task 13: Create voice_profiler.json

**Files:**
- Create: `n8n-workflows/voice_profiler.json`

Manual webhook trigger (you click "Test workflow" or hit the webhook URL). Lists all files in `01-Essays/`, reads each, sends to GPT-4o for voice extraction, saves result to `03-VoiceProfile/voice-profile.json`.

- [ ] **Step 1: Create voice_profiler.json**

```json
{
  "name": "voice_profiler",
  "nodes": [
    {
      "id": "webhook-trigger",
      "name": "Manual Trigger",
      "type": "n8n-nodes-base.manualTrigger",
      "position": [250, 300],
      "parameters": {},
      "typeVersion": 1
    },
    {
      "id": "list-essays",
      "name": "List Essays",
      "type": "n8n-nodes-base.httpRequest",
      "position": [450, 300],
      "parameters": {
        "method": "GET",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/01-Essays/' }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" }
          ]
        }
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "split-essays",
      "name": "Split Essay Files",
      "type": "n8n-nodes-base.splitOut",
      "position": [650, 300],
      "parameters": {
        "fieldToSplitOut": "files"
      },
      "typeVersion": 1
    },
    {
      "id": "read-essay",
      "name": "Read Essay Content",
      "type": "n8n-nodes-base.httpRequest",
      "position": [850, 300],
      "parameters": {
        "method": "GET",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/01-Essays/' + encodeURIComponent(typeof $json.files === 'string' ? $json.files : ($json.files.path || $json.files.name || '')) }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" }
          ]
        }
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "aggregate-essays",
      "name": "Aggregate All Essay Text",
      "type": "n8n-nodes-base.code",
      "position": [1050, 300],
      "parameters": {
        "mode": "runOnceForAllItems",
        "jsCode": "const items = $input.all();\nconst essays = items\n  .map(i => i.json.content || i.json.data || '')\n  .filter(t => t.length > 50)\n  .join('\\n\\n---ESSAY BREAK---\\n\\n');\nif (!essays) return [{ json: { error: 'No essays found in 01-Essays/ folder.' } }];\nreturn [{ json: { combined_essays: essays, essay_count: items.length } }];"
      },
      "typeVersion": 2
    },
    {
      "id": "extract-voice",
      "name": "Extract Voice Profile via GPT-4o",
      "type": "n8n-nodes-base.httpRequest",
      "position": [1250, 300],
      "parameters": {
        "method": "POST",
        "url": "https://api.openai.com/v1/chat/completions",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OPENAI_API_KEY }}" },
            { "name": "Content-Type", "value": "application/json" }
          ]
        },
        "sendBody": true,
        "body": "={{ JSON.stringify({ model: 'gpt-4o', messages: [{ role: 'system', content: 'You are an expert writing analyst. Analyze the provided essays and extract a detailed voice profile as JSON.' }, { role: 'user', content: 'Analyze these essays and return a JSON object with these fields: avg_sentence_length (number), vocabulary_complexity (low/medium/high), rhetorical_moves (array of strings), tone (string), common_themes (array of strings), structural_patterns (array of strings), stylistic_quirks (array of strings), example_phrases (array of 3-5 real phrases from the essays). Return ONLY the JSON, no explanation.\\n\\n' + $json.combined_essays.slice(0, 20000) }], max_tokens: 1500, temperature: 0 }) }}"
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "parse-voice",
      "name": "Parse Voice Profile",
      "type": "n8n-nodes-base.code",
      "position": [1450, 300],
      "parameters": {
        "jsCode": "const item = $input.all()[0].json;\nlet profileText = '';\nif (item.choices && item.choices[0]) {\n  profileText = item.choices[0].message.content;\n} else {\n  return [{ json: { error: 'GPT-4o call failed', raw: JSON.stringify(item) } }];\n}\nconst cleaned = profileText.replace(/```json\\n?/g, '').replace(/```/g, '').trim();\ntry {\n  const profile = JSON.parse(cleaned);\n  profile._generated_at = new Date().toISOString();\n  profile._essay_count = $('Aggregate All Essay Text').item.json.essay_count;\n  return [{ json: { voice_profile: JSON.stringify(profile, null, 2) } }];\n} catch(e) {\n  return [{ json: { error: 'Failed to parse voice profile JSON', raw: profileText } }];\n}"
      },
      "typeVersion": 2
    },
    {
      "id": "save-voice-profile",
      "name": "Save Voice Profile to Obsidian",
      "type": "n8n-nodes-base.httpRequest",
      "position": [1650, 300],
      "parameters": {
        "method": "PUT",
        "url": "={{ ($env.OBSIDIAN_API_URL || 'http://host.docker.internal:27123') + '/vault/03-VoiceProfile/voice-profile.json' }}",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            { "name": "Authorization", "value": "=Bearer {{ $env.OBSIDIAN_API_KEY }}" },
            { "name": "Content-Type", "value": "text/markdown" }
          ]
        },
        "sendBody": true,
        "body": "={{ $json.voice_profile }}"
      },
      "typeVersion": 4,
      "onError": "continueRegularOutput"
    },
    {
      "id": "done",
      "name": "Done",
      "type": "n8n-nodes-base.set",
      "position": [1850, 300],
      "parameters": {
        "values": {
          "string": [
            { "name": "message", "value": "Voice profile saved to 03-VoiceProfile/voice-profile.json. Open it in Obsidian to review." }
          ]
        }
      },
      "typeVersion": 2
    }
  ],
  "connections": {
    "Manual Trigger": { "main": [[{ "node": "List Essays", "type": "main", "index": 0 }]] },
    "List Essays": { "main": [[{ "node": "Split Essay Files", "type": "main", "index": 0 }]] },
    "Split Essay Files": { "main": [[{ "node": "Read Essay Content", "type": "main", "index": 0 }]] },
    "Read Essay Content": { "main": [[{ "node": "Aggregate All Essay Text", "type": "main", "index": 0 }]] },
    "Aggregate All Essay Text": { "main": [[{ "node": "Extract Voice Profile via GPT-4o", "type": "main", "index": 0 }]] },
    "Extract Voice Profile via GPT-4o": { "main": [[{ "node": "Parse Voice Profile", "type": "main", "index": 0 }]] },
    "Parse Voice Profile": { "main": [[{ "node": "Save Voice Profile to Obsidian", "type": "main", "index": 0 }]] },
    "Save Voice Profile to Obsidian": { "main": [[{ "node": "Done", "type": "main", "index": 0 }]] }
  },
  "settings": { "executionOrder": "v1" },
  "staticData": null,
  "tags": [{ "name": "scoutscholar" }]
}
```

---

## Task 14: Create Missing Obsidian Vault Directories and Fix Template

**Files:**
- Create: `obsidian-vault/02-Scholarships/Active/.gitkeep`
- Create: `obsidian-vault/02-Scholarships/Submitted/.gitkeep`
- Create: `obsidian-vault/02-Scholarships/Won/.gitkeep`
- Create: `obsidian-vault/03-VoiceProfile/voice-profile.json`
- Create: `obsidian-vault/04-System/daily-log.md`
- Create: `obsidian-vault/04-System/api-usage.md`
- Modify: `obsidian-vault/04-Templates/scholarship-template.md`

- [ ] **Step 1: Create .gitkeep files for the scholarship directories**

Create empty files at:
- `obsidian-vault/02-Scholarships/Active/.gitkeep`
- `obsidian-vault/02-Scholarships/Submitted/.gitkeep`
- `obsidian-vault/02-Scholarships/Won/.gitkeep`

Content: (empty)

- [ ] **Step 2: Create voice-profile.json placeholder**

`obsidian-vault/03-VoiceProfile/voice-profile.json`:
```json
{
  "_note": "Run the voice_profiler workflow in n8n to populate this file. Add your past essays to 01-Essays/ first.",
  "_generated_at": null,
  "_essay_count": 0,
  "avg_sentence_length": null,
  "vocabulary_complexity": null,
  "rhetorical_moves": [],
  "tone": null,
  "common_themes": [],
  "structural_patterns": [],
  "stylistic_quirks": [],
  "example_phrases": []
}
```

- [ ] **Step 3: Create daily-log.md**

`obsidian-vault/04-System/daily-log.md`:
```markdown
# ScoutScholar Daily Log

This file is auto-updated by n8n workflows:
- `deadline_monitor` appends deadline alerts every 6 hours
- `weekly_digest` appends weekly stats every Sunday at 9 AM

---

```

- [ ] **Step 4: Create api-usage.md**

`obsidian-vault/04-System/api-usage.md`:
```markdown
# API Usage Tracker

Track daily API call counts to stay within free tier limits.

| Date | Gemini Flash-Lite | Gemini Flash | OpenRouter | Local MLX |
|------|-------------------|--------------|------------|-----------|
| (auto-populated by n8n) | | | | |

**Free tier limits:**
- Gemini 2.5 Flash-Lite: 1,000 req/day
- Gemini 2.5 Flash: 250 req/day
- OpenRouter (DeepSeek R1 free): 50 req/day total
- Local MLX: unlimited

```

- [ ] **Step 5: Update scholarship-template.md**

Replace `obsidian-vault/04-Templates/scholarship-template.md` with:
```markdown
---
id: "{{scholarship_id}}"
title: "{{title}}"
status: discovered
tier:
score:
effort:
trust:
deadline: {{deadline}}
amount: {{amount}}
source_url: "{{source_url}}"
source: {{source}}
created: {{created_date}}
---

# {{title}}

**Sponsor:** {{source}}  |  **Deadline:** {{deadline}}  |  **Amount:** ${{amount}}
**Score:** {{score}}/100  |  **Effort:** {{effort}}/5  |  **Trust:** {{trust}}/100

## Description
{{description}}

## Eligibility
{{eligibility}}

## Essay Prompt
{{essay_prompt}}

## AI Draft Essay
_Draft will appear here after the pipeline generates it._

## Pre-filled Form Fields
```json
{}
```

## Your Notes
> Edit the draft above. When ready: change `status: discovered` to `status: APPROVED`
> n8n obsidian_watcher polls every 10 minutes and auto-submits when it sees APPROVED.

## Status Log
- {{created_date}}: Discovered via {{source}}
```

---

## Task 15: Add Dashboard Dockerfile + next.config.js

**Files:**
- Create: `dashboard/next.config.js`
- Create: `dashboard/Dockerfile`

The dashboard needs `output: 'standalone'` in next.config.js for Docker to serve it without running `next dev`. The Dockerfile does a multi-stage build: install → build → copy standalone output into a clean runner image.

- [ ] **Step 1: Create dashboard/next.config.js**

```javascript
/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  env: {
    DATABASE_URL: process.env.DATABASE_URL,
  },
};

module.exports = nextConfig;
```

- [ ] **Step 2: Create dashboard/Dockerfile**

```dockerfile
# ─── Build stage ────────────────────────────────────────────
FROM node:18-alpine AS builder
WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

# ─── Runner stage ────────────────────────────────────────────
FROM node:18-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production

# Copy standalone output (includes all server deps)
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

# If public/ directory exists, copy it too
# COPY --from=builder /app/public ./public

EXPOSE 3001

ENV PORT=3001
ENV HOSTNAME=0.0.0.0

CMD ["node", "server.js"]
```

---

## Task 16: Update docker-compose.yml

**Files:**
- Modify: `docker-compose.yml`

Three fixes:
1. `BROWSER_USE_URL` in n8n uses `${BROWSER_USE_PORT}` which is the HOST port mapping, not the internal container port. Hard-code to `:8000` (internal).
2. Add `GEMINI_FLASH_LITE_MODEL`, `GEMINI_FLASH_MODEL`, `OPENROUTER_MODEL`, `OPENAI_API_KEY` to n8n environment so workflows can access them via `$env`.
3. Add `dashboard` service.

- [ ] **Step 1: Write the complete updated docker-compose.yml**

```yaml
version: "3.8"

services:
  # ─── PostgreSQL ────────────────────────────────────────────
  postgres:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: ${POSTGRES_USER:-scoutscholar}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-scoutscholar_dev_change_me}
      POSTGRES_DB: ${POSTGRES_DB:-scoutscholar}
    ports:
      - "${POSTGRES_PORT:-5432}:5432"
    volumes:
      - ./docker-data/postgres:/var/lib/postgresql/data
      - ./db/init.sql:/docker-entrypoint-initdb.d/01-init.sql:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-scoutscholar}"]
      interval: 5s
      timeout: 5s
      retries: 5

  # ─── n8n ───────────────────────────────────────────────────
  n8n:
    image: n8nio/n8n:latest
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
    environment:
      # Database
      DB_TYPE: postgresdb
      DB_POSTGRESDB_HOST: postgres
      DB_POSTGRESDB_PORT: 5432
      DB_POSTGRESDB_DATABASE: ${POSTGRES_DB:-scoutscholar}
      DB_POSTGRESDB_USER: ${POSTGRES_USER:-scoutscholar}
      DB_POSTGRESDB_PASSWORD: ${POSTGRES_PASSWORD:-scoutscholar_dev_change_me}
      # n8n config
      N8N_PORT: ${N8N_PORT:-5678}
      N8N_ENCRYPTION_KEY: ${N8N_ENCRYPTION_KEY:-change_me_to_random_32_char_string}
      N8N_BASIC_AUTH_ACTIVE: ${N8N_BASIC_AUTH_ACTIVE:-true}
      N8N_BASIC_AUTH_USER: ${N8N_BASIC_AUTH_USER:-admin}
      N8N_BASIC_AUTH_PASSWORD: ${N8N_BASIC_AUTH_PASSWORD:-change_me}
      GENERIC_TIMEZONE: America/Los_Angeles
      # AI keys — passed to all workflow HTTP Request nodes via $env.*
      GEMINI_API_KEY: ${GEMINI_API_KEY:-}
      GEMINI_FLASH_LITE_MODEL: ${GEMINI_FLASH_LITE_MODEL:-gemini-2.5-flash-lite-preview}
      GEMINI_FLASH_MODEL: ${GEMINI_FLASH_MODEL:-gemini-2.5-flash-preview}
      OPENROUTER_API_KEY: ${OPENROUTER_API_KEY:-}
      OPENROUTER_MODEL: ${OPENROUTER_MODEL:-deepseek/deepseek-r1:free}
      OPENAI_API_KEY: ${OPENAI_API_KEY:-}
      # Local model (host.docker.internal → host machine)
      MLX_MODEL_SERVER_URL: ${MLX_MODEL_SERVER_URL:-http://host.docker.internal:8080/v1/chat/completions}
      MLX_MODEL_NAME: ${MLX_MODEL_NAME:-mlx-community/phi-4-4bit}
      # Browser-Use: always :8000 (internal container port — NOT the host mapping)
      BROWSER_USE_URL: http://browser-use:8000
      # Obsidian: http + port 27123
      OBSIDIAN_API_URL: ${OBSIDIAN_API_URL:-http://host.docker.internal:27123}
      OBSIDIAN_API_KEY: ${OBSIDIAN_API_KEY:-}
      OBSIDIAN_VAULT_PATH: ${OBSIDIAN_VAULT_PATH:-/obsidian-vault}
      # Safety limits
      MAX_DAILY_SUBMISSIONS: ${MAX_DAILY_SUBMISSIONS:-8}
      MIN_SUBMISSION_GAP_HOURS: ${MIN_SUBMISSION_GAP_HOURS:-4}
      AUTO_SUBMIT_ENABLED: ${AUTO_SUBMIT_ENABLED:-false}
    ports:
      - "${N8N_PORT:-5678}:5678"
    volumes:
      - ./docker-data/n8n:/home/node/.n8n
      - ./n8n-workflows:/workflows:ro
      - ./obsidian-vault:/obsidian-vault:ro
    extra_hosts:
      - "host.docker.internal:host-gateway"

  # ─── Browser-Use Service ───────────────────────────────────
  browser-use:
    build:
      context: ./browser-use
      dockerfile: Dockerfile
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
    environment:
      DATABASE_URL: ${DATABASE_URL:-postgresql://scoutscholar:scoutscholar_dev_change_me@postgres:5432/scoutscholar}
      GEMINI_API_KEY: ${GEMINI_API_KEY:-}
      GEMINI_FLASH_LITE_MODEL: ${GEMINI_FLASH_LITE_MODEL:-gemini-2.5-flash-lite-preview}
      GEMINI_FLASH_MODEL: ${GEMINI_FLASH_MODEL:-gemini-2.5-flash-preview}
      OPENROUTER_API_KEY: ${OPENROUTER_API_KEY:-}
      OPENROUTER_MODEL: ${OPENROUTER_MODEL:-deepseek/deepseek-r1:free}
      MLX_MODEL_SERVER_URL: ${MLX_MODEL_SERVER_URL:-http://host.docker.internal:8080/v1/chat/completions}
      MLX_MODEL_NAME: ${MLX_MODEL_NAME:-mlx-community/phi-4-4bit}
      BROWSER_USE_HEADLESS: ${BROWSER_USE_HEADLESS:-true}
      MAX_DAILY_SUBMISSIONS: ${MAX_DAILY_SUBMISSIONS:-8}
    ports:
      - "${BROWSER_USE_PORT:-8001}:8000"
    volumes:
      - ./docker-data/browser-use:/app/data
      - ./source_configs:/app/source_configs:ro
    shm_size: "2gb"
    extra_hosts:
      - "host.docker.internal:host-gateway"

  # ─── Dashboard ─────────────────────────────────────────────
  dashboard:
    build:
      context: ./dashboard
      dockerfile: Dockerfile
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
    environment:
      DATABASE_URL: ${DATABASE_URL:-postgresql://scoutscholar:scoutscholar_dev_change_me@postgres:5432/scoutscholar}
      NODE_ENV: production
    ports:
      - "${DASHBOARD_PORT:-3001}:3001"
    extra_hosts:
      - "host.docker.internal:host-gateway"
```

---

## Task 17: Fix QUICKSTART.md

**Files:**
- Modify: `QUICKSTART.md`

Two fixes: health check shows port 8000 but default external port is now 8001; missing entries for the 3 new workflows to import.

- [ ] **Step 1: Fix the health check port**

Change:
```bash
# Check Browser-Use health
curl http://localhost:8000/health
```
To:
```bash
# Check Browser-Use health (host port — see BROWSER_USE_PORT in .env)
curl http://localhost:8001/health
```

- [ ] **Step 2: Add new workflows to the import list**

Under "Import n8n Workflows" step 3, update the workflow list to:
```
   - `daily_discovery.json` — Scrapes scholarship sources daily at 6 AM
   - `score_new.json` — Scores new scholarships using AI cascade at 6:30 AM
   - `route_to_tier.json` — Archives low-scorers, routes no-essay scholarships at 7 AM
   - `draft_queue.json` — Generates essay drafts at 8 AM
   - `obsidian_watcher.json` — Watches for your manual approvals every 10 min
   - `auto_submit_queue.json` — Auto-submit queue at 10 AM (disabled by default)
   - `deadline_monitor.json` — Deadline alerts every 6 hours
   - `weekly_digest.json` — Weekly stats digest every Sunday 9 AM
   - `voice_profiler.json` — One-time voice extraction (trigger manually in n8n)
```

- [ ] **Step 3: Add voice profiler setup step**

After "Import n8n Workflows", add a new section:
```markdown
### 8. Run Voice Profiler (Optional but Recommended)

Before the pipeline generates essay drafts, give it your writing voice:

1. Add 2-5 of your past essays to `obsidian-vault/01-Essays/` as `.md` files
2. In n8n, open the `voice_profiler` workflow
3. Click "Test workflow"
4. Check `obsidian-vault/03-VoiceProfile/voice-profile.json` for the result

The profiler uses GPT-4o (requires `OPENAI_API_KEY` in `.env`). Run it again any time you add new essays.
```

---

## Spec Coverage Check

| Spec Requirement | Task |
|---|---|
| Browser needed for JS sites (user note) | Task 2 |
| submitter.py llm=None crash | Task 3 |
| scrape_method field missing | Tasks 2 + 4 |
| Missing source configs (ucsc_cs, scholarshipowl, STEM) | Task 4 |
| OBSIDIAN_API_URL wrong (https, port 27124) | Tasks 5 + 6 |
| obsidian_watcher 30min→10min | Task 6 |
| obsidian_watcher doesn't filter for APPROVED | Task 6 |
| daily_discovery missing Obsidian note creation | Task 7 |
| daily_discovery missing sources | Task 7 |
| score_new OpenRouter wrong model | Task 8 |
| draft_queue wrong Obsidian URL | Task 9 |
| Missing route_to_tier workflow | Task 10 |
| Missing deadline_monitor workflow | Task 11 |
| Missing weekly_digest workflow | Task 12 |
| Missing voice_profiler workflow | Task 13 |
| Missing 02-Scholarships/Active+Submitted+Won | Task 14 |
| Missing 03-VoiceProfile | Task 14 |
| Missing 04-System/daily-log + api-usage | Task 14 |
| Template missing tier/effort/trust fields | Task 14 |
| Dashboard not Dockerized | Tasks 15 + 16 |
| docker-compose BROWSER_USE_URL uses host port var | Task 16 |
| docker-compose missing model name env vars | Task 16 |
| QUICKSTART wrong health check port | Task 17 |
| QUICKSTART missing new workflows | Task 17 |
