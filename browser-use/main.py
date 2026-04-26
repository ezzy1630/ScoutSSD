from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime
import html as _html_module
import hmac
import json
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from model_router import env_truthy
from statuses import PrepStatus
from db import fetch_one, get_conn
from openclaw_bridge import openclaw_status_payload, require_openclaw_action_access
from repositories import (
    fetch_preparation,
    fetch_submission_packet,
    fetch_supervisor_counts,
    get_pending_reviews,
    get_preparation_with_draft,
    list_recent_system_events,
    list_recommenders,
    list_source_connection_status,
    list_submission_audit_summary,
    log_essay_rating,
    log_system_event,
    mark_preparation_approved,
    mark_preparation_denied,
    reconcile_approved_deliveries,
)
from session_store import SessionStore, load_saved_session
from source_connect import spawn_connect_helper, state_has_auth_artifacts as _state_has_auth_artifacts
from supervisor import SupervisorService


load_dotenv()

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = Path("/app/source_configs") if Path("/app/source_configs").exists() else REPO_ROOT / "source_configs"
OBSIDIAN_ROOT = Path("/obsidian-vault") if Path("/obsidian-vault").exists() else REPO_ROOT / "obsidian-vault"
profile_env = os.getenv("PROFILE_SUMMARY_PATH", "00-Profile/profile-summary.md")
profile_candidate = Path(profile_env)
if profile_candidate.is_absolute():
    PROFILE_PATH = profile_candidate
elif profile_candidate.parts and profile_candidate.parts[0] == "obsidian-vault":
    PROFILE_PATH = REPO_ROOT / profile_candidate
else:
    PROFILE_PATH = OBSIDIAN_ROOT / profile_candidate
ESSAY_DIR = OBSIDIAN_ROOT / "01-Essays"
DATA_DIR = Path("/app/data") if Path("/app/data").exists() else REPO_ROOT / "docker-data/browser-use"
DOCUMENTS_DIR = Path(os.getenv("SCOUTSCHOLAR_DOCUMENTS_DIR", str(REPO_ROOT / "data/application-docs")))
SCHEMA_PATH = Path("/schema/init.sql") if Path("/schema/init.sql").exists() else REPO_ROOT / "db/init.sql"
SESSION_DIR = DATA_DIR / "sessions"
CONNECT_HELPER_PATH = REPO_ROOT / "browser-use/connect_source_host.py"
OPERATOR_TOKEN_HEADER = "X-ScoutScholar-Operator-Token"


def apply_schema() -> None:
    sql = SCHEMA_PATH.read_text()
    with get_conn() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql)


class ScrapeRequest(BaseModel):
    source: str


class SubmitRequest(BaseModel):
    scholarship_id: str
    draft_content: str
    submission_url: str


class ConnectSourceRequest(BaseModel):
    source: str


class ReviewActionRequest(BaseModel):
    comment: str | None = None


class EssayRatingRequest(BaseModel):
    draft_id: str
    rating: int  # 1–5
    comment: str | None = None


class DeliveryCallbackRequest(BaseModel):
    preparation_id: str
    action: str  # 'approve' or 'deny'
    comment: str | None = None
    secret: str | None = None


class HealthResponse(BaseModel):
    status: str
    database: str
    sources_loaded: int
    supervisor_running: bool


def _resolve_submission_url(scholarship: dict) -> str:
    verified_live_url = scholarship.get("verified_live_url")
    if verified_live_url:
        return str(verified_live_url)

    raise ValueError(
        "Scholarship does not have a verified live application target; refusing to submit against an unverified URL."
    )


def _build_submitter_packet(scholarship: dict, saved_packet: dict | None, fallback_draft_content: str, *, documents: list[dict] | None = None) -> dict:
    packet = dict(saved_packet or {})
    packet.setdefault("scholarship_title", str(scholarship.get("title") or "Unknown scholarship"))
    packet.setdefault("source_name", str(scholarship.get("source") or ""))
    packet.setdefault("essay_prompt", scholarship.get("essay_prompt"))
    packet.setdefault("fields", [])
    packet.setdefault("documents", documents or [])
    if not packet.get("draft_content"):
        packet["draft_content"] = fallback_draft_content
    return packet


def _discover_standard_documents(documents_dir: Path) -> list[dict]:
    if not documents_dir.exists():
        return []

    matches: list[tuple[int, str, Path]] = []
    for path in sorted(documents_dir.iterdir()):
        if not path.is_file():
            continue
        lowered = path.name.lower()
        if "resume" in lowered:
            matches.append((0, "resume", path))
        elif "transcript" in lowered:
            matches.append((1, "transcript", path))
        elif "fafsa" in lowered:
            matches.append((2, "fafsa", path))
        elif lowered == "sar.pdf" or "sar" in lowered:
            matches.append((3, "sar", path))

    return [
        {
            "document_type": document_type,
            "path": str(path),
            "filename": path.name,
            "autonomous_upload_allowed": False,
            "last_modified_at": datetime.fromtimestamp(path.stat().st_mtime).isoformat(),
        }
        for _, document_type, path in sorted(matches, key=lambda item: (item[0], item[2].name.lower()))
    ]


def final_submit_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED", default=False)


def supervisor_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_SUPERVISOR_ENABLED", default=True)


def _h(text):
    """HTML-escape user-controlled text to prevent XSS."""
    if text is None:
        return ""
    return _html_module.escape(str(text))


def _h_attr(text):
    """Escape for safe use inside HTML attribute values and JS string literals."""
    if text is None:
        return ""
    s = str(text)
    s = s.replace("\\", "\\\\")
    s = s.replace("'", "\\'")
    s = s.replace('"', '\\"')
    s = _html_module.escape(s)
    return s


_re_tag = re.compile(r"<[^>]*>")

def _strip_tags(text):
    """Remove any <...> tag fragments from text so dangerous attribute names
    like onerror/onclick never appear even inside escaped content."""
    if text is None:
        return ""
    return _re_tag.sub("", str(text))


_secret_warning_logged = False


def _verify_callback_secret(request: Request) -> bool:
    """Verify the callback secret from the request header or query param."""
    global _secret_warning_logged
    expected = os.environ.get("SCOUTSCHOLAR_CALLBACK_SECRET", "")
    if not expected:
        if not _secret_warning_logged:
            logger.warning(
                "SCOUTSCHOLAR_CALLBACK_SECRET is not set — webhook endpoints are UNAUTHENTICATED. Set this in production!"
            )
            _secret_warning_logged = True
        return True
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        provided = auth_header[7:]
    else:
        provided = str(request.query_params.get("secret", ""))
    return hmac.compare_digest(provided, expected)


def _source_supports_interactive_connect(config: dict) -> bool:
    return bool(config.get("login_required") or config.get("supports_auth") or config.get("connect_url"))


def interactive_connect_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT", default=False)


def operator_token() -> str:
    return os.getenv("SCOUTSCHOLAR_OPERATOR_TOKEN", "").strip()


def require_operator_token(request: Request) -> None:
    expected = operator_token()
    if not expected:
        return
    provided = request.headers.get(OPERATOR_TOKEN_HEADER, "").strip()
    if provided != expected:
        raise HTTPException(403, "Missing or invalid operator token")


_rate_limit_store: dict[str, list[float]] = defaultdict(list)
RATE_LIMIT_PER_MINUTE = 60


def _check_rate_limit(key: str) -> bool:
    now = time.time()
    window = _rate_limit_store[key]
    _rate_limit_store[key] = [t for t in window if now - t < 60]
    if len(_rate_limit_store[key]) >= RATE_LIMIT_PER_MINUTE:
        return False
    _rate_limit_store[key].append(now)
    return True


def _validate_uuid(value: str) -> bool:
    return bool(re.match(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', value.lower()))


def _validate_preparation_id(preparation_id: str) -> bool:
    return _validate_uuid(preparation_id)


def _check_db_connection() -> str:
    try:
        from db import fetch_one
        fetch_one("SELECT 1 AS ok")
        return "connected"
    except Exception:
        return "disconnected"


@asynccontextmanager
async def lifespan(app: FastAPI):
    apply_schema()
    if not os.environ.get("SCOUTSCHOLAR_CALLBACK_SECRET", ""):
        logger.warning(
            "SCOUTSCHOLAR_CALLBACK_SECRET is not set — webhook endpoints are UNAUTHENTICATED. Set this in production!"
        )
    app.state.session_store = SessionStore(SESSION_DIR)
    app.state.supervisor = None
    if supervisor_enabled():
        supervisor = SupervisorService(
            source_dir=SOURCE_DIR,
            profile_path=PROFILE_PATH,
            essay_dir=ESSAY_DIR,
            data_dir=DATA_DIR,
            tick_seconds=int(os.getenv("SUPERVISOR_TICK_SECONDS", "30")),
        )
        app.state.supervisor = supervisor
        await supervisor.start()
    try:
        yield
    finally:
        if app.state.supervisor is not None:
            await app.state.supervisor.stop()


app = FastAPI(title="ScoutScholar Browser-Use Service", version="2.0.0", lifespan=lifespan)

ALLOWED_ORIGINS = os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8000").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start
    logger.info(f"{request.method} {request.url.path} -> {response.status_code} ({duration:.3f}s)")
    return response


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'"
    return response


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    if not _check_rate_limit(client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
    response = await call_next(request)
    return response


@app.get("/health", response_model=HealthResponse)
async def health():
    db_status = "ok"
    try:
        fetch_one("SELECT 1 AS ok")
    except Exception as exc:  # pragma: no cover - runtime protection
        db_status = f"error: {exc}"

    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        database=db_status,
        sources_loaded=len(list(SOURCE_DIR.glob("*.json"))),
        supervisor_running=getattr(app.state.supervisor, "_running", False),
    )


@app.get("/healthz")
async def healthz():
    return {
        "status": "ok",
        "version": os.environ.get("APP_VERSION", "dev"),
        "database": _check_db_connection(),
    }


@app.get("/supervisor/status")
async def supervisor_status():
    if app.state.supervisor is None:
        return {
            "running": False,
            "enabled": False,
            "message": "Supervisor disabled by SCOUTSCHOLAR_SUPERVISOR_ENABLED=false",
        }
    return app.state.supervisor.status_payload()


@app.get("/supervisor/events")
async def supervisor_events():
    return {"events": list_recent_system_events(limit=50)}


@app.post("/supervisor/tick")
async def supervisor_tick(request: Request):
    require_operator_token(request)
    if app.state.supervisor is None:
        raise HTTPException(503, "Supervisor is disabled on this host")
    action = await app.state.supervisor.run_tick()
    return {"ok": True, "action": action, "counts": fetch_supervisor_counts()}


@app.post("/knowledge/refresh")
async def refresh_knowledge(request: Request):
    require_operator_token(request)
    if app.state.supervisor is None:
        raise HTTPException(503, "Supervisor is disabled on this host")
    await app.state.supervisor.sync_knowledge()
    return {"ok": True}


@app.get("/openclaw/status")
async def openclaw_status():
    return openclaw_status_payload(
        supervisor_enabled=supervisor_enabled,
        interactive_connect_enabled=interactive_connect_enabled,
        final_submit_enabled=final_submit_enabled,
        queues=fetch_supervisor_counts(),
    )


@app.post("/openclaw/actions/run-supervisor-tick")
async def openclaw_run_supervisor_tick(request: Request):
    require_operator_token(request)
    require_openclaw_action_access("run-supervisor-tick")
    return await supervisor_tick(request)


@app.post("/openclaw/actions/refresh-knowledge")
async def openclaw_refresh_knowledge(request: Request):
    require_operator_token(request)
    require_openclaw_action_access("refresh-knowledge")
    return await refresh_knowledge(request)


@app.post("/openclaw/actions/connect-source")
async def openclaw_connect_source(req: ConnectSourceRequest, request: Request):
    require_operator_token(request)
    require_openclaw_action_access("connect-source")
    return await connect_source(req, request)


@app.post("/scrape")
async def scrape(req: ScrapeRequest, request: Request):
    require_operator_token(request)
    if app.state.supervisor is None:
        raise HTTPException(503, "Supervisor is disabled on this host")
    configs = {path.stem for path in SOURCE_DIR.glob("*.json")}
    if req.source not in configs:
        raise HTTPException(404, f"Source config not found: {req.source}")
    await app.state.supervisor.discover_source(req.source)
    return {"ok": True, "source": req.source}


@app.get("/sources/status")
async def source_status():
    return {"sources": list_source_connection_status(SOURCE_DIR)}


@app.post("/sources/connect")
async def connect_source(req: ConnectSourceRequest, request: Request):
    require_operator_token(request)
    if not interactive_connect_enabled():
        raise HTTPException(503, "Interactive source connect is temporarily disabled on this host")

    config_path = SOURCE_DIR / f"{req.source}.json"
    if not config_path.exists():
        raise HTTPException(404, f"Source config not found: {req.source}")

    config = json.loads(config_path.read_text())
    if not _source_supports_interactive_connect(config):
        raise HTTPException(400, f"Source does not support interactive auth: {req.source}")

    result = spawn_connect_helper(
        req.source,
        helper_path=CONNECT_HELPER_PATH,
        python_bin=os.getenv("SCOUTSCHOLAR_PYTHON_BIN") or os.sys.executable,
    )
    return {"ok": True, "source": req.source, **result}


@app.get("/preparations")
async def preparations():
    rows = fetch_one(
        """
        SELECT json_agg(row_to_json(preps)) AS data
        FROM (
            SELECT ap.id, ap.status, ap.priority_score, ap.blocker_reason, ap.current_url,
                   ap.platform_step,
                   s.title, s.source, s.deadline, s.amount
            FROM application_preparations ap
            JOIN scholarships s ON s.id = ap.scholarship_id
            ORDER BY ap.priority_score DESC, ap.updated_at DESC
            LIMIT 100
        ) preps
        """
    )
    return {"preparations": rows["data"] or []}


@app.post("/submit")
async def submit(req: SubmitRequest, request: Request):
    require_operator_token(request)
    auto_submit = env_truthy("AUTO_SUBMIT_ENABLED", default=False)
    if not auto_submit:
        return {"status": "disabled", "message": "Auto-submit is disabled. Set AUTO_SUBMIT_ENABLED=true to enable."}

    scholarship = fetch_one("SELECT * FROM scholarships WHERE id = %s", (req.scholarship_id,))
    if not scholarship:
        raise HTTPException(404, "Scholarship not found")

    try:
        submission_url = _resolve_submission_url(dict(scholarship))
    except ValueError as exc:
        return {"status": "blocked", "message": str(exc)}

    submission_packet = _build_submitter_packet(
        dict(scholarship),
        fetch_submission_packet(req.scholarship_id),
        req.draft_content,
        documents=_discover_standard_documents(DOCUMENTS_DIR),
    )

    from submitter import run_submitter

    result = await run_submitter(
        submission_url=submission_url,
        submission_packet=submission_packet,
        scholarship_id=req.scholarship_id,
        storage_state=load_saved_session(
            str(scholarship.get("source") or ""),
            root_dir=SESSION_DIR,
        ),
        finalize_submission=final_submit_enabled(),
    )

    platform = submission_url.split("/")[2] if "://" in submission_url else "unknown"
    with get_conn() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO submissions (scholarship_id, submission_url, screenshot_path, status, metadata)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    req.scholarship_id,
                    submission_url,
                    result.get("screenshot_path"),
                    result.get("status", "submitted"),
                    json.dumps(result.get("metadata", {})),
                ),
            )
    if result.get("status") == PrepStatus.SUBMITTED:
        cursor.execute("UPDATE scholarships SET status = %s WHERE id = %s", (PrepStatus.SUBMITTED, req.scholarship_id))
                cursor.execute(
                    """
                    INSERT INTO rate_limits (platform, submission_date, count)
                    VALUES (%s, CURRENT_DATE, 1)
                    ON CONFLICT (platform, submission_date)
                    DO UPDATE SET count = rate_limits.count + 1
                    """,
                    (platform,),
                )
    log_system_event("submission_attempt", "Manual submission endpoint invoked", {"scholarship_id": req.scholarship_id})
    return result


# ─── Submission Audit (item 3) ───────────────────────────────────────────────

@app.get("/submissions/audit")
async def submissions_audit(limit: int = 100):
    return {"submissions": list_submission_audit_summary(limit=limit)}


# ─── Review Flow (items 5 & 10) ─────────────────────────────────────────────

@app.get("/review/pending")
async def review_pending(limit: int = 20):
    return {"preparations": get_pending_reviews(limit=limit)}


@app.post("/review/{preparation_id}/approve")
async def review_approve(preparation_id: str, request: Request, req: ReviewActionRequest | None = None):
    if not _validate_preparation_id(preparation_id):
        raise HTTPException(status_code=400, detail="Invalid preparation ID format")
    require_operator_token(request)
    prep = get_preparation_with_draft(preparation_id)
    if not prep:
        raise HTTPException(404, "Preparation not found")
    mark_preparation_approved(preparation_id, comment=req.comment if req else None)
    return {"ok": True, "preparation_id": preparation_id, "status": PrepStatus.APPROVED_TO_SUBMIT}


@app.post("/review/{preparation_id}/deny")
async def review_deny(preparation_id: str, request: Request, req: ReviewActionRequest | None = None):
    if not _validate_preparation_id(preparation_id):
        raise HTTPException(status_code=400, detail="Invalid preparation ID format")
    require_operator_token(request)
    prep = get_preparation_with_draft(preparation_id)
    if not prep:
        raise HTTPException(404, "Preparation not found")
    mark_preparation_denied(preparation_id, comment=req.comment if req else None)
    return {"ok": True, "preparation_id": preparation_id, "status": PrepStatus.DENIED}


@app.post("/api/preparations/{preparation_id}/approve")
async def approve_preparation(preparation_id: str, request: Request):
    if not _validate_preparation_id(preparation_id):
        raise HTTPException(status_code=400, detail="Invalid preparation ID format")
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    comment = body.get("comment", "Approved via dashboard")
    mark_preparation_approved(preparation_id, comment)
    return {"status": "approved", "preparation_id": preparation_id}


@app.post("/api/preparations/{preparation_id}/deny")
async def deny_preparation(preparation_id: str, request: Request):
    if not _validate_preparation_id(preparation_id):
        raise HTTPException(status_code=400, detail="Invalid preparation ID format")
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    comment = body.get("comment", "Denied via dashboard")
    mark_preparation_denied(preparation_id, comment)
    return {"status": "denied", "preparation_id": preparation_id}


@app.post("/api/preparations/{preparation_id}/submit")
async def submit_preparation(preparation_id: str):
    if not _validate_preparation_id(preparation_id):
        raise HTTPException(status_code=400, detail="Invalid preparation ID format")
    prep = fetch_preparation(preparation_id)
    if not prep:
        raise HTTPException(status_code=404, detail="Preparation not found")
    if prep.get("status") != PrepStatus.APPROVED_TO_SUBMIT:
        raise HTTPException(status_code=400, detail=f"Cannot submit preparation with status: {prep.get('status')}")
    from db import execute as db_execute
    db_execute(
        "UPDATE application_preparations SET status = %s, updated_at = NOW() WHERE id = %s",
        (PrepStatus.QUEUED_FOR_SUBMISSION, preparation_id),
    )
    return {"status": PrepStatus.QUEUED_FOR_SUBMISSION, "preparation_id": preparation_id}


# ─── Essay Rating (item 9) ───────────────────────────────────────────────────

@app.post("/essay/{scholarship_id}/rate")
async def rate_essay(scholarship_id: str, req: EssayRatingRequest, request: Request):
    require_operator_token(request)
    if not (1 <= req.rating <= 5):
        raise HTTPException(400, "Rating must be between 1 and 5")
    scholarship = fetch_one("SELECT id FROM scholarships WHERE id = %s", (scholarship_id,))
    if not scholarship:
        raise HTTPException(404, "Scholarship not found")
    log_essay_rating(scholarship_id, req.draft_id, req.rating, req.comment)
    return {"ok": True, "scholarship_id": scholarship_id, "rating": req.rating}


# ─── Ops Review UI (item 10) ─────────────────────────────────────────────────

def _render_prep_card(prep: dict) -> str:
    prep_id = str(prep.get("preparation_id") or prep.get("id") or "")
    title = str(prep.get("title") or "Unknown")
    source = _strip_tags(str(prep.get("source") or ""))
    amount = prep.get("amount")
    deadline = prep.get("deadline")
    score = prep.get("priority_score")
    essay_prompt = str(prep.get("essay_prompt") or "")
    draft_content = str(prep.get("draft_content") or "")
    current_url = _strip_tags(str(prep.get("current_url") or ""))
    screenshot_paths = prep.get("screenshot_paths") or []
    status = _strip_tags(str(prep.get("status") or ""))
    submit_disabled = "disabled" if status != PrepStatus.APPROVED_TO_SUBMIT else ""

    amount_str = f"${amount:,.0f}" if isinstance(amount, (int, float)) else str(amount or "—")
    deadline_str = str(deadline) if deadline else "—"
    score_str = f"{score:.1f}" if score is not None else "—"

    screenshot_html = ""
    paths = screenshot_paths if isinstance(screenshot_paths, list) else []
    if paths:
        img_name = _h(Path(paths[0]).name)
        screenshot_html = f'<img src="/screenshots/{img_name}" alt="screenshot" style="max-width:100%;border:1px solid #ccc;margin-top:8px;border-radius:4px">'

    essay_section = ""
    if essay_prompt:
        essay_section = f"""
        <div class="field-label">Essay prompt</div>
        <div class="essay-prompt">{_h(essay_prompt)}</div>
        """
    if draft_content:
        truncated = draft_content[:3000] + ("…" if len(draft_content) > 3000 else "")
        essay_section += f"""
        <div class="field-label">Draft essay</div>
        <pre class="draft">{_h(truncated)}</pre>
        """

    url_html = ""
    if current_url:
        display_url = _h(current_url[:80] + "…") if len(current_url) > 80 else _h(current_url)
        url_html = f"<div class='url'><a href='{_h_attr(current_url)}' target='_blank'>{display_url}</a></div>"

    return f"""
<div class="card" id='prep-{_h_attr(prep_id)}'>
  <div class="card-header">
    <span class="title">{_h(title)}</span>
    <span class="badge badge-{_h(status)}">{_h(status.replace("_", " "))}</span>
  </div>
  <div class="meta">
    <span>💰 {_h(amount_str)}</span>
    <span>📅 {_h(deadline_str)}</span>
    <span>🔗 {_h(source)}</span>
    <span>⭐ {_h(score_str)}</span>
  </div>
  {url_html}
  {screenshot_html}
  {essay_section}
  <div class="actions">
    <button class="btn btn-approve" onclick='approvePrep("{_h_attr(prep_id)}")'>✅ Approve</button>
    <button class="btn btn-deny" onclick='denyPrep("{_h_attr(prep_id)}")'>❌ Deny</button>
    <button class="btn btn-submit" onclick='submitPrep("{_h_attr(prep_id)}")' {submit_disabled}>🚀 Submit Application</button>
  </div>
</div>
"""


_OPS_UI_CSS = """
  body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 20px; }
  h1 { color: #38bdf8; margin-bottom: 4px; }
  .subtitle { color: #64748b; font-size: 14px; margin-bottom: 24px; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 20px; margin-bottom: 20px; }
  .card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
  .title { font-size: 18px; font-weight: 600; color: #f1f5f9; }
  .badge { font-size: 11px; padding: 3px 8px; border-radius: 99px; font-weight: 500; text-transform: uppercase; }
  .badge-ready_for_review { background: #166534; color: #86efac; }
  .badge-research_ready { background: #1e3a5f; color: #7dd3fc; }
  .badge-blocked_action_needed { background: #7f1d1d; color: #fca5a5; }
  .meta { display: flex; gap: 16px; font-size: 13px; color: #94a3b8; margin-bottom: 12px; flex-wrap: wrap; }
  .url { font-size: 12px; color: #60a5fa; margin-bottom: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .field-label { font-size: 11px; text-transform: uppercase; color: #64748b; letter-spacing: .05em; margin: 12px 0 4px; }
  .essay-prompt { background: #0f172a; padding: 10px 14px; border-radius: 6px; font-size: 14px; color: #cbd5e1; border-left: 3px solid #38bdf8; }
  pre.draft { background: #0f172a; padding: 14px; border-radius: 6px; font-size: 13px; color: #e2e8f0; white-space: pre-wrap; word-break: break-word; max-height: 400px; overflow-y: auto; }
  .actions { margin-top: 16px; display: flex; gap: 10px; }
  .btn { padding: 8px 18px; border: none; border-radius: 6px; font-size: 14px; font-weight: 500; cursor: pointer; }
  .btn-approve { background: #166534; color: #dcfce7; }
  .btn-approve:hover { background: #15803d; }
  .btn-deny { background: #7f1d1d; color: #fee2e2; }
.btn-deny:hover { background: #991b1b; }
.btn-submit { background: #166534; color: #dcfce7; }
.btn-submit:hover { background: #15803d; }
.btn-submit:disabled { background: #475569; color: #94a3b8; cursor: not-allowed; }
.empty { text-align: center; color: #475569; padding: 60px 0; font-size: 16px; }
  .refresh { font-size: 12px; color: #475569; margin-left: 12px; }
"""

_OPS_UI_JS = """
async function submitPrep(prepId) {
    if (!confirm('Submit this application? This will trigger browser automation to fill and submit the form.')) return;
    const resp = await fetch(`/api/preparations/${prepId}/submit`, {method: 'POST'});
    const data = await resp.json();
    if (data.status === 'queued_for_submission') { alert('Application queued for submission!'); location.reload(); }
    else { alert('Error: ' + JSON.stringify(data)); }
}
async function approvePrep(prepId) {
    const comment = prompt('Approval comment (optional):', 'Approved');
    const resp = await fetch(`/api/preparations/${prepId}/approve`, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({comment: comment || 'Approved via dashboard'})
    });
    const data = await resp.json();
    if (data.status === 'approved') location.reload();
}
async function denyPrep(prepId) {
    const comment = prompt('Denial reason:', 'Not qualified');
    const resp = await fetch(`/api/preparations/${prepId}/deny`, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({comment: comment || 'Denied via dashboard'})
    });
    const data = await resp.json();
    if (data.status === 'denied') location.reload();
}
"""


@app.get("/ops/ui", response_class=HTMLResponse)
async def ops_ui():
    pending = get_pending_reviews(limit=25)
    cards_html = "".join(_render_prep_card(dict(p)) for p in pending)
    if not cards_html:
        cards_html = '<div class="empty">🎉 No preparations pending review right now.</div>'

    counts = fetch_supervisor_counts()
    total_ready = counts.get(PrepStatus.READY_FOR_REVIEW, 0)
    total_research = counts.get(PrepStatus.RESEARCH_READY, 0)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>ScoutScholar — Review Queue</title>
        <style>{_OPS_UI_CSS}</style>
    </head>
    <body>
        <h1>ScoutScholar Review Queue</h1>
        <p class="subtitle">
        {total_ready} ready for review &nbsp;·&nbsp; {total_research} research ready
        <a class="refresh" href="/ops/ui">↻ Refresh</a>
        </p>
        {cards_html}
    <script>{_OPS_UI_JS}</script>
    </body>
</html>"""
    return HTMLResponse(content=html)


@app.get("/ops/ui/{preparation_id}", response_class=HTMLResponse)
async def ops_ui_detail(preparation_id: str):
    if not _validate_preparation_id(preparation_id):
        raise HTTPException(400, "Invalid preparation ID format")
    prep = get_preparation_with_draft(preparation_id)
    if not prep:
        raise HTTPException(404, "Preparation not found")
    card = _render_prep_card(dict(prep))
    html = f"""<!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8">
      <title>ScoutScholar — Review: {_h(prep.get("title", ""))}</title>
        <style>{_OPS_UI_CSS}</style>
    </head>
    <body>
        <h1><a href="/ops/ui" style="color:#38bdf8;text-decoration:none">← Review Queue</a></h1>
        {card}
    <script>{_OPS_UI_JS}</script>
    </body>
</html>"""
    return HTMLResponse(content=html)


# ─── Ops Delivery Callback (Telegram webhook / external approve trigger) ────

@app.post("/ops/delivery/callback")
async def delivery_callback(req: DeliveryCallbackRequest, request: Request):
    """Secure endpoint for external triggers (Telegram poller, n8n, etc.) to
    approve or deny a preparation without needing a browser session.

    Protected by SCOUTSCHOLAR_CALLBACK_SECRET env var if set.
    """
    if not _verify_callback_secret(request):
        raise HTTPException(status_code=403, detail="Invalid callback secret")

    if not _validate_preparation_id(req.preparation_id):
        raise HTTPException(status_code=400, detail="Invalid preparation ID format")

    prep = get_preparation_with_draft(req.preparation_id)
    if not prep:
        raise HTTPException(404, "Preparation not found")

    if req.action == "approve":
        mark_preparation_approved(req.preparation_id, comment=req.comment)
        return {"ok": True, "preparation_id": req.preparation_id, "status": PrepStatus.APPROVED_TO_SUBMIT}
    elif req.action == "deny":
        mark_preparation_denied(req.preparation_id, comment=req.comment)
        return {"ok": True, "preparation_id": req.preparation_id, "status": PrepStatus.DENIED}
    else:
        raise HTTPException(400, f"Unknown action: {req.action!r}. Use 'approve' or 'deny'.")


@app.post("/ops/reconcile")
async def ops_reconcile(request: Request):
    require_operator_token(request)
    """Fix the approval-submission gap: promote any approved notification rows
    to approved_to_submit in application_preparations."""
    count = reconcile_approved_deliveries()
    return {"ok": True, "reconciled": count}


# ─── Sources Health Check (session freshness monitoring) ──────────────────

@app.get("/sources/health")
async def sources_health():
    """Check session file age and connection freshness for each source.
    Alerts via Telegram if any source session is >7 days old.
    """
    import time
    from datetime import datetime, timezone

    STALE_DAYS = int(os.getenv("SCOUTSCHOLAR_SESSION_STALE_DAYS", "7"))
    stale_threshold_secs = STALE_DAYS * 86400
    now = datetime.now(timezone.utc)

    statuses = list_source_connection_status(SOURCE_DIR)
    health_rows = []
    stale_sources = []

    for row in statuses:
        source_name = str(row.get("source_name") or "")
        session_path = row.get("session_path")
        last_verified_at = row.get("last_verified_at")
        connection_status = str(row.get("status") or "never_connected")

        session_age_days: float | None = None
        session_mtime: str | None = None
        is_stale = False

        if session_path:
            p = Path(session_path)
            if p.exists():
                mtime = p.stat().st_mtime
                age_secs = time.time() - mtime
                session_age_days = round(age_secs / 86400, 1)
                session_mtime = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()
                if age_secs > stale_threshold_secs:
                    is_stale = True
            else:
                is_stale = True

        if last_verified_at:
            verified_age = (now - last_verified_at).total_seconds()
            if verified_age > stale_threshold_secs:
                is_stale = True

        if connection_status in {"reauth_required", "expired", "failed"}:
            is_stale = True

        health_row = {
            "source_name": source_name,
            "connection_status": connection_status,
            "session_age_days": session_age_days,
            "session_mtime": session_mtime,
            "last_verified_at": last_verified_at.isoformat() if last_verified_at else None,
            "is_stale": is_stale,
        }
        health_rows.append(health_row)
        if is_stale:
            stale_sources.append(source_name)

    if stale_sources:
        try:
            from discord_bot import send_simple_message, is_discord_configured
            if is_discord_configured():
                import asyncio
                msg = f"Stale session alert: {', '.join(stale_sources)} (>{STALE_DAYS}d since last verification)"
                asyncio.create_task(send_simple_message(msg, channel="errors"))
        except Exception:
            pass

    return {"sources": health_rows, "stale_count": len(stale_sources)}


# ─── Recommender Tracking ─────────────────────────────────────────────

@app.get("/recommenders")
async def get_recommenders(limit: int = 50):
    """List all pending recommendation letter requests with draft emails."""
    return {"recommenders": list_recommenders(limit=limit)}
