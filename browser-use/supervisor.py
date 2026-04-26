from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import os
import signal
import time
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlparse

import httpx

from application_targets import classify_page, extract_application_link
from application_prep import build_canonical_fields, summarize_preparation
from statuses import PrepStatus
from answer_bank import build_answer_bank
from essay_engine import build_grounded_outline, compose_grounded_draft, score_source_overlap, truth_check_draft
from fact_ledger import extract_fact_records
from profile_loader import load_profile
from qualification import qualify_scholarship
from repositories import (
    attach_draft_to_preparation,
    fetch_fact_map,
    fetch_preparation,
    fetch_supervisor_counts,
    get_source_success_rates,
    increment_preparation_retry,
    list_answer_bank,
    list_approved_preparations,
    list_blocked_preparations,
    list_pending_preparations,
    list_retryable_auth_preparations,
    list_recent_system_events,
    list_source_connection_status,
    list_scholarships_for_processing,
    list_source_configs,
    log_system_event,
    mark_preparation_approved,
    mark_scholarship_expired,
    record_browser_run,
    record_source_run,
    replace_answer_bank,
    replace_fact_ledger,
    replace_preparation_fields,
    source_last_run,
    store_discovered_fields,
    update_scholarship_evaluation,
    update_scholarship_urls,
    upsert_recommender,
    upsert_source_connection,
    upsert_draft,
    upsert_preparation,
    upsert_scholarships,
)
from model_router import env_truthy
from session_store import load_saved_session

logger = logging.getLogger(__name__)

_shutdown_requested = False


def _handle_signal(signum, frame):
    global _shutdown_requested
    _shutdown_requested = True
    logger.info("Shutdown signal received, finishing current tick...")


def select_next_action(state: Dict[str, object]) -> Dict[str, object]:
    approved_preparations = sorted(
        state.get("approved_preparations", []),
        key=lambda item: item.get("priority_score", 0), # type: ignore[union-attr]
        reverse=True,
    )
    if approved_preparations:
        preparation = approved_preparations[0]
        return {"type": "submit", "preparation_id": preparation["preparation_id"], "scholarship": preparation["scholarship"]}

    auth_retry_preparations = sorted(
        state.get("auth_retry_preparations", []),
        key=lambda item: item.get("priority_score", 0), # type: ignore[union-attr]
        reverse=True,
    )
    if auth_retry_preparations:
        preparation = auth_retry_preparations[0]
        return {"type": "prepare_application", "preparation_id": preparation["preparation_id"]}

    stale_sources = sorted(
        state.get("stale_sources", []),
        key=lambda item: item.get("yield_score", 0), # type: ignore[union-attr]
        reverse=True,
    )
    if stale_sources:
        source = stale_sources[0]
        return {"type": "discover_source", "source": source["source"]}

    pending_preparations = sorted(
        state.get("pending_preparations", []),
        key=lambda item: item.get("priority_score", 0), # type: ignore[union-attr]
        reverse=True,
    )
    if pending_preparations:
        preparation = pending_preparations[0]
        priority_score = float(preparation.get("priority_score", 0))
        essay_quality_score = float(preparation.get("essay_quality_score", 0))
        if priority_score >= 90 and essay_quality_score >= 80:
            mark_preparation_approved(
                preparation["preparation_id"],
                comment="Auto-approved: priority_score >= 90 and essay_quality_score >= 80",
            )
            scholarship = preparation.get("scholarship", {})
            return {"type": "submit", "preparation_id": preparation["preparation_id"], "scholarship": scholarship}
        return {"type": "prepare_application", "preparation_id": preparation["preparation_id"]}

    return {"type": "idle"}


class SupervisorService:
    def __init__(self, *, source_dir: Path, profile_path: Path, essay_dir: Path, data_dir: Path, tick_seconds: int = 30):
        self.source_dir = source_dir
        self.profile_path = profile_path
        self.essay_dir = essay_dir
        self.data_dir = data_dir
        self.tick_seconds = tick_seconds
        self._lock = asyncio.Lock()
        self._running = False
        self._task: asyncio.Task | None = None
        self.last_tick_at: str | None = None
        self.last_action: Dict[str, object] = {"type": "idle"}
        self.last_error: str | None = None
        self._last_auth_gate_signature: str | None = None
        # Tracks when we last forced a discovery run per source (prevents queue starvation)
        self._last_forced_discovery: Dict[str, datetime] = {}
    # Tracks which preparation_ids have had a notification sent recently (dedup)
    self._notification_sent_at: Dict[str, datetime] = {}

    # Human escalation is only needed for these categories — everything else auto-resolves
    HUMAN_ESCALATION_BLOCKERS = {"captcha_required", "recommender_required", "identity_required"}
    # These blockers mean the item is dead — skip it
    AUTO_SKIP_BLOCKERS = {"eligibility", "verification_failed"}

    def _resolve_blocker_category(
        self,
        *,
        blocker_reason: str | None,
        review_summary: Dict[str, object],
        url_status: str | None,
    ) -> str | None:
        reason = (blocker_reason or "").lower()
        if "eligibility mismatch" in reason or "not eligible" in reason or "gender mismatch" in reason:
            return "eligibility"
        if url_status == "login_required":
            return "auth_required"
        if url_status in {"dead", "closed"}:
            return "verification_failed"
        # Detect human-escalation categories from blocker reason text
        if any(word in reason for word in ("captcha", "robot", "recaptcha")):
            return "captcha_required"
        if any(word in reason for word in ("recommendation", "letter of rec", "reference letter")):
            return "recommender_required"
        if any(word in reason for word in ("government id", "photo id", "passport", "ssn", "identity")):
            return "identity_required"
        blocker_category = review_summary.get("blocker_category")
        return str(blocker_category) if blocker_category else None

    def _needs_human_escalation(self, blocker_category: str | None) -> bool:
        return blocker_category in self.HUMAN_ESCALATION_BLOCKERS

    def _should_auto_skip(self, blocker_category: str | None, url_status: str | None) -> bool:
        return blocker_category in self.AUTO_SKIP_BLOCKERS or url_status in {"dead", "closed"}

    def _resolve_platform_step(
        self,
        *,
        source_name: str,
        url_status: str,
        page_kind: str | None,
        current_url: str | None,
        manual_handoff: bool = False,
    ) -> str:
        if manual_handoff:
            return "manual_handoff"
        if page_kind == "confirmation":
            return "submitted_confirmation"
        if url_status == "login_required":
            return "auth_gate"
        if page_kind == "review":
            return "review_step"
        if url_status == "verified":
            return "apply_step"
        return "public_detail"

    async def start(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        await self.sync_knowledge()
        self._running = True
        self._task = asyncio.create_task(self.run_forever())
        log_system_event("supervisor_started", "Supervisor loop started", {"tick_seconds": self.tick_seconds})

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def run_forever(self) -> None:
        consecutive_errors = 0
        while self._running:
            try:
                await self.run_tick()
                consecutive_errors = 0
            except Exception as exc:  # pragma: no cover - runtime protection
                consecutive_errors += 1
                self.last_error = str(exc)
                log_system_event("supervisor_error", "Supervisor tick failed", {"error": str(exc)})
                # Exponential backoff: 30s, 60s, 120s, 240s, cap at 300s
                backoff = min(300, self.tick_seconds * (2 ** (consecutive_errors - 1)))
                await asyncio.sleep(backoff)
                continue
            await asyncio.sleep(self.tick_seconds)

    async def run_tick(self, *, force_scrape: bool = False) -> Dict[str, object]:
        async with self._lock:
            state = self.inspect_state()
            if force_scrape:
                action = {"type": "discover_source"}
                stale_sources = sorted(
                    state.get("stale_sources", []),
                    key=lambda item: item.get("yield_score", 0),  # type: ignore[union-attr]
                    reverse=True,
                )
                if stale_sources:
                    action["source"] = stale_sources[0]["source"]
                else:
                    for config in list_source_configs(self.source_dir):
                        if config.get("enabled", True) is False:
                            continue
                        action["source"] = config["name"]
                        break
            else:
                action = select_next_action(state)
            self.last_action = action
        self.last_tick_at = datetime.now(timezone.utc).isoformat()

        auth_blocked_sources = state.get("auth_blocked_sources", [])
        if auth_blocked_sources:
            blocked_source = auth_blocked_sources[0]
            gate_signature = f"{blocked_source.get('source', 'unknown')}:{blocked_source.get('status', 'unknown')}"
            if self._last_auth_gate_signature != gate_signature:
                log_system_event(
                    "source_auth_waiting",
                    "A login-required source is waiting for authentication",
                    {"source": blocked_source.get("source", "unknown")},
                )
                self._last_auth_gate_signature = gate_signature
        else:
            self._last_auth_gate_signature = None

        # ── Force a discovery run for overdue daily sources before normal queue work.
        # Prevents discovery from being starved when there are many pending preparations.
        await self._force_discovery_cycle_if_overdue()

        if action["type"] == "discover_source":
            await self.discover_source(str(action["source"]))
        elif action["type"] == "prepare_application":
            await self.refresh_preparation(str(action["preparation_id"]))
        elif action["type"] == "submit":
            await self.submit_application(
                str(action["preparation_id"]),
                action["scholarship"],
            )

        await self.process_scholarships(limit=3)
        return action


    async def _force_discovery_cycle_if_overdue(
        self,
        *,
        overdue_hours: float = 20.0,
        cooldown_minutes: float = 60.0,
    ) -> None:
        """Force a discovery run for daily sources that haven't run in overdue_hours.

        Ensures at least one discovery run per day even when preparations dominate
        the work queue. Uses per-source cooldown to prevent back-to-back forced runs.
        """
        now = datetime.now(timezone.utc)
        configs = {config["name"]: config for config in list_source_configs(self.source_dir)}
        for source_name, config in configs.items():
            if config.get("enabled", True) is False:
                continue
            if config.get("schedule") not in {"daily", None}:
                continue
            # Skip if we forced discovery for this source recently
            last_forced = self._last_forced_discovery.get(source_name)
            if last_forced and (now - last_forced).total_seconds() < cooldown_minutes * 60:
                continue
            last_run = source_last_run(source_name)
            if last_run and last_run.get("last_scraped_at"):
                age = (now - last_run["last_scraped_at"]).total_seconds() / 3600
                if age < overdue_hours:
                    continue
            # This source is overdue — force a discovery run
            self._last_forced_discovery[source_name] = now
            log_system_event(
                "forced_discovery",
                f"Forcing overdue discovery run for {source_name}",
                {"source": source_name, "overdue_hours": overdue_hours},
            )
            try:
                await self.discover_source(source_name)
            except Exception as exc:
                log_system_event("forced_discovery_error", f"Forced discovery failed for {source_name}: {exc}", {"source": source_name})


    def inspect_state(self) -> Dict[str, object]:
        stale_sources: List[Dict[str, object]] = []
        auth_blocked_sources: List[Dict[str, object]] = []
        now = datetime.now(timezone.utc)
        connection_statuses = {
            row["source_name"]: row
            for row in list_source_connection_status(self.source_dir)
        }
        connected_sources = sorted(
            source_name
            for source_name, connection in connection_statuses.items()
            if connection.get("status") == "connected"
        )

        for config in list_source_configs(self.source_dir):
            if config.get("enabled", True) is False:
                continue
            connection = connection_statuses.get(config["name"], {})
            if config.get("login_required") and connection.get("status") not in {"connected"}:
                auth_blocked_sources.append(
                    {
                        "source": config["name"],
                        "status": str(connection.get("status") or "never_connected"),
                    }
                )
                continue
            last_run = source_last_run(config["name"])
            if self._source_is_stale(config, last_run, now):
                source_name = config["name"]
                if source_name == "scholarships360":
                    yield_score = 90
                elif source_name == "bold_org":
                    yield_score = 80
                elif source_name == "ucsc_financial_aid":
                    yield_score = 70
                elif source_name == "fastweb":
                    yield_score = 55
                else:
                    yield_score = 45 if config["scrape_method"] == "browser_use" else 35
                stale_sources.append(
                    {
                        "source": source_name,
                        "yield_score": yield_score,
                    }
                )

        approved_rows = list_approved_preparations()
        approved_preparations = []
        for row in approved_rows:
            scholarship = {
                "id": row.get("scholarship_id"),
                "title": row.get("title"),
                "source": row.get("source"),
                "source_url": row.get("source_url"),
                "application_url": row.get("application_url"),
                "verified_live_url": row.get("verified_live_url"),
                "amount": row.get("amount"),
                "deadline": row.get("deadline"),
                "essay_prompt": row.get("essay_prompt"),
                "eligibility": row.get("eligibility"),
            }
            approved_preparations.append({
                "preparation_id": row["preparation_id"],
                "priority_score": row.get("priority_score", 0),
                "scholarship": scholarship,
            })

        pending_rows = list_pending_preparations()
        pending_preparations = []
        for row in pending_rows:
            scholarship = {
                "id": row.get("scholarship_id"),
                "title": row.get("title"),
                "source": row.get("source"),
                "source_url": row.get("source_url"),
                "application_url": row.get("application_url"),
                "verified_live_url": row.get("verified_live_url"),
                "amount": row.get("amount"),
                "deadline": row.get("deadline"),
                "essay_prompt": row.get("essay_prompt"),
                "eligibility": row.get("eligibility"),
            }
            pending_preparations.append({
                "preparation_id": row["preparation_id"],
                "priority_score": row.get("priority_score", 0),
                "essay_quality_score": row.get("essay_quality_score", 0),
                "scholarship": scholarship,
            })

        stale_names = [s["source"] for s in stale_sources]
        auth_blocked_names = [s["source"] for s in auth_blocked_sources]
        if stale_names or auth_blocked_names:
            try:
                from discord_bot import send_simple_message, is_discord_configured
                if is_discord_configured():
                    parts = []
                    if stale_names:
                        parts.append(f"Stale sources: {', '.join(stale_names)}")
                    if auth_blocked_names:
                        parts.append(f"Auth-blocked sources: {', '.join(auth_blocked_names)}")
                    import asyncio
                    asyncio.create_task(send_simple_message("\n".join(parts), channel="errors"))
            except Exception:
                logger.warning("Failed to send Discord stale/auth source notification", exc_info=True)

        return {
            "auth_blocked_sources": auth_blocked_sources,
            "stale_sources": stale_sources,
            "approved_preparations": approved_preparations,
            "auth_retry_preparations": list_retryable_auth_preparations(connected_sources),
            "pending_preparations": pending_preparations,
            "blocked_preparations": list_blocked_preparations(),
            "qualified_scholarships": list_scholarships_for_processing(limit=10),
        }

    def status_payload(self) -> Dict[str, object]:
        return {
            "running": self._running,
            "tick_seconds": self.tick_seconds,
            "last_tick_at": self.last_tick_at,
            "last_action": self.last_action,
            "last_error": self.last_error,
            "counts": fetch_supervisor_counts(),
            "recent_events": list_recent_system_events(limit=10),
        }

    async def sync_knowledge(self) -> None:
        profile = load_profile(self.profile_path)
        facts = extract_fact_records(profile["text"], source_path=str(self.profile_path))
        answer_bank = build_answer_bank(self.essay_dir)
        replace_fact_ledger(facts)
        replace_answer_bank(answer_bank)
        log_system_event(
            "knowledge_sync",
            "Refreshed fact ledger and answer bank",
            {"fact_count": len(facts), "answer_bank_entries": len(answer_bank)},
        )

    async def discover_source(self, source_name: str) -> None:
        from scraper import run_scraper

        configs = {config["name"]: config for config in list_source_configs(self.source_dir)}
        config = configs[source_name]
        if config.get("enabled", True) is False:
            return
        items = await run_scraper(config, max_items=12)
        normalized_items = []
        for item in items:
            listing_url = item.get("listing_url") or item.get("source_url") or config["url"]
            detail_url = item.get("detail_url") or listing_url
            application_url = item.get("application_url") or item.get("source_url") or detail_url
            normalized_items.append(
                {
                    **item,
                    "listing_url": listing_url,
                    "detail_url": detail_url,
                    "application_url": application_url,
                    "source_url": item.get("source_url") or listing_url,
                    "url_status": item.get("url_status", "candidate"),
                    "fingerprint": hashlib.sha256(
                        f"{item.get('title', '')}-{source_name}".encode()
                    ).hexdigest(),
                }
            )
        created = upsert_scholarships(normalized_items, source_name)
        record_source_run(source_name, len(normalized_items), created, "ok")
        log_system_event(
            "discovery_run",
            f"Discovered scholarships from {source_name}",
            {"source": source_name, "items_found": len(normalized_items), "new_items": created},
        )

    async def process_scholarships(self, *, limit: int) -> None:
        facts = fetch_fact_map()
        answer_bank = list_answer_bank()
        source_success_rates = get_source_success_rates()
        scholarships = list_scholarships_for_processing(limit=limit)
        for scholarship in scholarships:
            await self.prepare_scholarship(scholarship, facts, answer_bank, source_success_rates)

    async def refresh_preparation(self, preparation_id: str) -> None:
        preparation = fetch_preparation(preparation_id)
        if not preparation:
            return
        scholarship = {
            "id": preparation["scholarship_id"],
            "title": preparation["title"],
            "source": preparation["source"],
            "source_url": preparation["source_url"],
            "amount": preparation["amount"],
            "deadline": preparation["deadline"],
            "essay_prompt": preparation["essay_prompt"],
            "eligibility": preparation.get("eligibility"),
        }
        await self.prepare_scholarship(
            scholarship,
            fetch_fact_map(),
            list_answer_bank(),
            get_source_success_rates(),
        )

    async def submit_application(self, preparation_id: str, scholarship: Dict[str, object]) -> None:
        from form_submitter import browser_use_submit
        from discord_bot import send_submission_result
        from db import execute as db_execute

        log_system_event(
            "submission_started",
            f"Starting submission for preparation {preparation_id}",
            {"preparation_id": preparation_id, "scholarship_id": str(scholarship.get("id", ""))},
        )
        try:
            result = await browser_use_submit(preparation_id, scholarship)
            success = result.get("success", False)
            details = result.get("details", "")
            if success:
                db_execute(
                    """UPDATE application_preparations
SET status = %s, submitted_at = NOW(), updated_at = NOW()
WHERE id = %s""",
                    (PrepStatus.SUBMITTED, preparation_id),
                )
                log_system_event(
                    "submission_succeeded",
                    f"Submission succeeded for preparation {preparation_id}",
                    {"preparation_id": preparation_id, "details": details},
                )
            else:
                db_execute(
                    """UPDATE application_preparations
SET status = %s, blocker_reason = %s, updated_at = NOW()
WHERE id = %s""",
                    (PrepStatus.SUBMISSION_FAILED, details[:500] if details else "Unknown error", preparation_id),
                )
                log_system_event(
                    "submission_failed",
                    f"Submission failed for preparation {preparation_id}",
                    {"preparation_id": preparation_id, "details": details},
                )
            try:
                await send_submission_result(preparation_id, success, details)
            except Exception as notify_exc:
                log_system_event(
                    "submission_notification_error",
                    f"Failed to send submission notification: {notify_exc}",
                    {"preparation_id": preparation_id},
                )
        except Exception as exc:
            db_execute(
                """UPDATE application_preparations
SET status = %s, blocker_reason = %s, updated_at = NOW()
WHERE id = %s""",
                (PrepStatus.SUBMISSION_FAILED, str(exc)[:500], preparation_id),
            )
            log_system_event(
                "submission_error",
                f"Submission error for preparation {preparation_id}: {exc}",
                {"preparation_id": preparation_id, "error": str(exc)},
            )
        try:
            await send_submission_result(preparation_id, False, str(exc))
        except Exception:
            logger.warning("Failed to send submission failure notification for %s", preparation_id, exc_info=True)

    async def prepare_scholarship(
        self,
        scholarship: Dict[str, object],
        facts: Dict[str, object],
        answer_bank: List[Dict[str, object]],
        source_success_rates: Dict[str, float] | None = None,
    ) -> None:
        qualification = qualify_scholarship(scholarship, facts, source_success_rates)
        days_until_deadline = qualification.get("days_until_deadline")
        if days_until_deadline is not None and int(days_until_deadline) < 0:
            update_scholarship_evaluation(
                str(scholarship["id"]),
                score=0.0,
                reasons=qualification["reasons"] or ["Deadline passed: scholarship appears expired"],
            status=PrepStatus.EXPIRED,
        )
        return
        update_scholarship_evaluation(
            str(scholarship["id"]),
            score=float(qualification["priority_score"]),
            reasons=qualification["reasons"] or ["Qualified by deterministic rules"],
            status=PrepStatus.SCORED,
        )

        all_canonical_fields = build_canonical_fields(facts)
        screenshot_paths = []
        should_prepare_artifacts = bool(qualification["eligible"])

        # ── URL verification first so we know the live URL ──────────────────
        url_verification = await self.verify_application_url(
            scholarship_id=str(scholarship["id"]),
            listing_url=str(scholarship.get("listing_url") or scholarship.get("source_url") or ""),
            detail_url=str(scholarship.get("detail_url") or scholarship.get("listing_url") or scholarship.get("source_url") or ""),
            application_url=str(scholarship.get("application_url") or scholarship.get("source_url") or ""),
            source_name=str(scholarship.get("source") or ""),
        )

        # ── Dynamic field discovery (item 4) ─────────────────────────────────
        # Only run discovery when we have a verified live URL and the feature is enabled
        discovered_field_names: List[str] = []
        live_url = str(url_verification.get("verified_live_url") or "")
        if should_prepare_artifacts and live_url and self._field_discovery_enabled():
            from field_discovery import discover_form_fields, filter_fields_to_discovered
            session_state = self._load_session_state(str(scholarship.get("source") or ""))
            discovered_field_names = await discover_form_fields(live_url, str(scholarship.get("source") or ""), session_state)
            active_fields = filter_fields_to_discovered(all_canonical_fields, discovered_field_names)
        else:
            from field_discovery import filter_fields_to_discovered
            active_fields = all_canonical_fields

        field_map = {field["field_name"]: field["value"] for field in active_fields}

        if should_prepare_artifacts and scholarship.get("source_url") and self._background_browser_enabled():
            screenshot = await self.capture_preview(
                str(scholarship["id"]),
                live_url or str(scholarship.get("application_url") or scholarship.get("detail_url") or scholarship.get("source_url")),
                source_name=str(scholarship.get("source") or ""),
            )
            if screenshot:
                screenshot_paths.append(screenshot)
                # ── Gemini Vision eligibility extraction for needs_review scholarships ──
                if bool(qualification.get("needs_review")) and screenshot:
                    try:
                        from vision_eligibility import extract_eligibility_from_screenshot, merge_vision_eligibility, gemini_vision_enabled
                        if gemini_vision_enabled():
                            vision_result = extract_eligibility_from_screenshot(screenshot)
                            if vision_result:
                                enriched_eligibility = merge_vision_eligibility(
                                    str(scholarship.get("eligibility") or ""),
                                    vision_result,
                                )
                                scholarship = dict(scholarship)
                                scholarship["eligibility"] = enriched_eligibility
                                # Re-qualify with enriched eligibility data
                                qualification = qualify_scholarship(scholarship, facts, source_success_rates)
                                log_system_event(
                                    "vision_eligibility_applied",
                                    f"Gemini Vision enriched eligibility for {scholarship['title']}",
                                    {"scholarship_id": str(scholarship["id"]), "vision_result": vision_result},
                                )
                    except Exception as exc:
                        log_system_event("vision_eligibility_error", f"Vision eligibility failed: {exc}", {"scholarship_id": str(scholarship["id"])})

        essay_prompt = scholarship.get("essay_prompt")
        essay_ready = False
        essay_status = "not_needed"
        draft_id = None
        truth_result: Dict[str, object] = {"ready": False, "unsupported_sentences": []}
        outline: Dict[str, object] = {"story_candidates": [], "fact_support": []}
        overlap_result = {"blocked": False, "max_ngram_overlap": 0.0, "reused_sentences": []}
        if should_prepare_artifacts and essay_prompt:
            outline = build_grounded_outline(str(essay_prompt), self._facts_as_records(facts), answer_bank)
            draft = compose_grounded_draft(str(essay_prompt), outline, facts)
            supported_phrases = [str(value) for value in facts.values() if value]
            truth_result = truth_check_draft(draft, supported_phrases)
            source_texts = self._story_source_texts(outline.get("story_candidates", []))
            overlap_result = score_source_overlap(draft, source_texts)
            essay_ready = truth_result["ready"] and not overlap_result["blocked"]
            essay_status = "grounded_ready" if essay_ready else "needs_revision"
            if essay_ready:
                draft_id = upsert_draft(str(scholarship["id"]), draft, len(draft.split()), "grounded-story-composer")
                field_map["essay"] = draft
        elif not should_prepare_artifacts:
            essay_status = "not_applicable"

        # Build required_fields from what the form actually needs
        # If discovery succeeded, use only discovered fields; otherwise use defaults
        if discovered_field_names:
            canonical_names = {cf["field_name"] for cf in all_canonical_fields}
            required_fields = [f for f in discovered_field_names if f in canonical_names]
            if "essay" not in required_fields and essay_prompt:
                required_fields.append("essay")
        else:
            required_fields = ["full_name", "email", "school", "major"]
            if should_prepare_artifacts and essay_prompt:
                required_fields.append("essay")

        summary = summarize_preparation(
            required_fields=required_fields,
            available_fields=field_map,
            essay_ready=essay_ready or not essay_prompt,
            screenshots=screenshot_paths,
            verified_live_url=url_verification.get("verified_live_url"),
            url_status=str(url_verification.get("url_status")),
            overlap_blocked=bool(overlap_result["blocked"]),
            overlap_score=float(overlap_result["max_ngram_overlap"]),
        )
        summary["essay_truth"] = {
            "ready": essay_ready,
            "unsupported_sentences": truth_result["unsupported_sentences"] if should_prepare_artifacts and essay_prompt else [],
            "story_sources": [entry.get("source_path") for entry in outline.get("story_candidates", [])] if should_prepare_artifacts and essay_prompt else [],
            "fact_keys": [record.get("key") for record in outline.get("fact_support", [])] if should_prepare_artifacts and essay_prompt else [],
            "overlap": overlap_result,
        }
        summary["url_resolution"] = url_verification

        blocker_reason = None
        status = "qualified"
        if not qualification["eligible"]:
            blocker_reason = qualification["reasons"][0] if qualification["reasons"] else "Eligibility mismatch"
            status = PrepStatus.BLOCKED_ACTION_NEEDED
        elif summary["status"] == PrepStatus.READY_FOR_REVIEW:
            status = PrepStatus.READY_FOR_REVIEW
        elif summary["status"] == PrepStatus.RESEARCH_READY:
            status = PrepStatus.RESEARCH_READY
        elif summary["status"] == PrepStatus.BLOCKED_ACTION_NEEDED:
            blocker_reason = ", ".join(summary["missing_requirements"]) or (
                "Essay overlap too high" if overlap_result["blocked"] else str(url_verification.get("url_status"))
            )
            status = PrepStatus.BLOCKED_ACTION_NEEDED

        resolved_blocker_category = self._resolve_blocker_category(
            blocker_reason=blocker_reason,
            review_summary=summary,
            url_status=str(url_verification.get("url_status") or ""),
        )
        if resolved_blocker_category:
            summary["blocker_category"] = resolved_blocker_category

        # ── Auto-skip: closed/dead scholarships expire immediately (item 5) ──
        if self._should_auto_skip(resolved_blocker_category, str(url_verification.get("url_status") or "")):
            mark_scholarship_expired(str(scholarship["id"]), reason=blocker_reason or "Auto-expired: scholarship closed or dead")
            log_system_event(
                "scholarship_auto_expired",
                f"Auto-expired: {scholarship['title']}",
                {"scholarship_id": str(scholarship["id"]), "reason": blocker_reason, "url_status": url_verification.get("url_status")},
            )
            return

        # ── Human escalation flag (item 5) ───────────────────────────────────
        summary["needs_human_escalation"] = self._needs_human_escalation(resolved_blocker_category)

        platform_step = str(url_verification.get("platform_step") or "")
        if platform_step:
            summary["platform_step"] = platform_step

        review_reached_at = None
        confirmation_reached_at = None
        if platform_step == "review_step":
            review_reached_at = datetime.now(timezone.utc).isoformat()
        elif platform_step == "submitted_confirmation":
            confirmation_reached_at = datetime.now(timezone.utc).isoformat()

        preparation_id = upsert_preparation(
            str(scholarship["id"]),
            status=status,
            tier=str(qualification["tier"]),
            priority_score=float(qualification["priority_score"]),
            needs_review=bool(qualification["needs_review"]),
            blocker_reason=blocker_reason,
            qualification_data=qualification,
            review_summary=summary,
            essay_status=essay_status,
            essay_draft_id=draft_id,
            current_url=str(
                url_verification.get("verified_live_url")
                or url_verification.get("application_url")
                or scholarship.get("application_url")
                or scholarship.get("detail_url")
                or scholarship.get("source_url")
                or ""
            ),
            screenshot_paths=screenshot_paths,
            platform_step=platform_step or None,
            review_reached_at=review_reached_at,
            confirmation_reached_at=confirmation_reached_at,
        )
        record_browser_run(
            source_name=str(scholarship.get("source") or ""),
            scholarship_id=str(scholarship["id"]),
            preparation_id=preparation_id,
            phase=platform_step or None,
            status="completed" if status in {PrepStatus.READY_FOR_REVIEW, PrepStatus.RESEARCH_READY} else "blocked",
            current_url=str(
                url_verification.get("verified_live_url")
                or url_verification.get("application_url")
                or scholarship.get("application_url")
                or scholarship.get("detail_url")
                or scholarship.get("source_url")
                or ""
            ),
            details=url_verification,
            screenshot_path=screenshot_paths[0] if screenshot_paths else None,
        )
        replace_preparation_fields(preparation_id, active_fields)
        # Store discovered field names on the preparation (item 4)
        if discovered_field_names:
            store_discovered_fields(preparation_id, discovered_field_names)
        if draft_id:
            attach_draft_to_preparation(preparation_id, draft_id)

        update_status = "draft_ready" if status == PrepStatus.READY_FOR_REVIEW else PrepStatus.SCORED
        update_scholarship_evaluation(
            str(scholarship["id"]),
            score=float(qualification["priority_score"]),
            reasons=qualification["reasons"] or ["Prepared for review"],
            status=update_status,
        )
        log_system_event(
            "preparation_updated",
            f"Preparation updated for {scholarship['title']}",
            {
                "scholarship_id": str(scholarship["id"]),
                "status": status,
                "priority_score": qualification["priority_score"],
                "blocker_reason": blocker_reason,
            },
        )

        # ── Recommender tracking: insert a recommenders row when a rec letter is required ──
        if resolved_blocker_category == "recommender_required":
            try:
                upsert_recommender(
                    str(scholarship["id"]),
                    preparation_id,
                    scholarship_title=str(scholarship.get("title") or ""),
                )
                log_system_event(
                    "recommender_upserted",
                    f"Recommender row created for {scholarship['title']}",
                    {"scholarship_id": str(scholarship["id"])},
                )
            except Exception as exc:
                log_system_event("recommender_error", f"Failed to upsert recommender: {exc}", {"scholarship_id": str(scholarship["id"])})

        # ── Discord notification: send review embed for ready items, digest for others ──
        if status in {PrepStatus.READY_FOR_REVIEW, PrepStatus.RESEARCH_READY}:
            try:
                from discord_bot import send_review_notification, is_discord_configured
                if is_discord_configured():
                    await send_review_notification(preparation_id)
            except Exception:
                logger.warning("Failed to send review notification for %s", preparation_id, exc_info=True)
        elif status == "qualified":
            try:
                from discord_bot import send_simple_message, is_discord_configured
                if is_discord_configured():
                    msg = f"Scholarship qualified: {scholarship.get('title', 'Unknown')} (score: {qualification['priority_score']:.1f})"
                    import asyncio
                    asyncio.create_task(send_simple_message(msg, channel="digest"))
            except Exception:
                logger.warning("Failed to send qualified scholarship digest notification", exc_info=True)
        elif status == PrepStatus.BLOCKED_ACTION_NEEDED and blocker_reason:
            try:
                from discord_bot import send_simple_message, is_discord_configured
                if is_discord_configured():
                    msg = f"Preparation blocked: {scholarship.get('title', 'Unknown')} — {blocker_reason}"
                    import asyncio
                    asyncio.create_task(send_simple_message(msg, channel="errors"))
            except Exception:
                logger.warning("Failed to send blocked preparation notification", exc_info=True)

    async def verify_application_url(
        self,
        *,
        scholarship_id: str,
        listing_url: str,
        detail_url: str,
        application_url: str,
        source_name: str,
    ) -> Dict[str, object]:
        candidates = [candidate for candidate in [application_url, detail_url, listing_url] if candidate]
        if not candidates:
            update_scholarship_urls(scholarship_id, verified_live_url=None, url_status="unknown", url_error="No candidate URLs")
            return {"url_status": "unknown", "verified_live_url": None}

        chosen = candidates[0]
        status = "candidate"
        http_status = None
        error = None
        verified_live_url = None
        resolved_application_url = application_url
        session_state = self._load_session_state(source_name)
        final_page_kind = None
        manual_handoff = False

        try:
            async with httpx.AsyncClient(
                timeout=15,
                follow_redirects=True,
                verify=env_truthy("SCOUTSCHOLAR_ALLOW_INSECURE_TLS", default=False),
            ) as client:
                response = await client.get(chosen, headers={"User-Agent": "Mozilla/5.0"})
                http_status = response.status_code
                final_url = str(response.url)
                if response.status_code == 404:
                    status = "dead"
                    error = "404"
                elif response.status_code >= 400:
                    status = "dead"
                    error = f"HTTP {response.status_code}"
                elif self._looks_closed(response.text):
                    status = "closed"
                    error = "Application appears closed"
                else:
                    page_info = classify_page(final_url, response.text, source_name)
                    page_kind = str(page_info["page_kind"])
                    final_page_kind = page_kind
                    if page_kind in {"application", "review"}:
                        status = "verified"
                        verified_live_url = final_url
                        manual_handoff = not self._url_uses_source_session(final_url, source_name)
                    elif page_kind == "confirmation":
                        status = "verified"
                        verified_live_url = final_url
                    elif page_kind == "login":
                        status = "login_required"
                        verified_live_url = None
                        error = "Authenticated navigation required"
                    elif source_name == "bold_org" and page_kind == "detail":
                        status = "login_required"
                        verified_live_url = None
                        error = "Authenticated navigation required"
                    elif page_kind in {"listing", "detail", "unknown"}:
                        outbound_url = extract_application_link(final_url, response.text, source_name)
                        if outbound_url and outbound_url != final_url:
                            resolved_application_url = outbound_url
                            outbound_response = await client.get(outbound_url, headers={"User-Agent": "Mozilla/5.0"})
                            http_status = outbound_response.status_code
                            outbound_final_url = str(outbound_response.url)
                            external_sponsor_path = (
                                source_name == "scholarships360"
                                and "apply through the scholarship program" in response.text.lower()
                            )
                            if outbound_response.status_code == 404:
                                status = "dead"
                                error = "404"
                            elif outbound_response.status_code >= 400:
                                status = "dead"
                                error = f"HTTP {outbound_response.status_code}"
                            elif self._looks_closed(outbound_response.text):
                                status = "closed"
                                error = "Application appears closed"
                            else:
                                outbound_info = classify_page(outbound_final_url, outbound_response.text, source_name)
                                outbound_kind = str(outbound_info["page_kind"])
                                final_page_kind = outbound_kind
                                if outbound_kind in {"application", "review"}:
                                    status = "verified"
                                    verified_live_url = outbound_final_url
                                    error = None
                                    manual_handoff = not self._url_uses_source_session(outbound_final_url, source_name)
                                elif outbound_kind == "confirmation":
                                    status = "verified"
                                    verified_live_url = outbound_final_url
                                    error = None
                                    manual_handoff = not self._url_uses_source_session(outbound_final_url, source_name)
                                elif outbound_kind == "login":
                                    status = "login_required"
                                    verified_live_url = None
                                    error = "Authenticated navigation required"
                                elif external_sponsor_path:
                                    status = "login_required"
                                    verified_live_url = None
                                    error = "External sponsor application target requires manual access"
                                else:
                                    status = "research_needed"
                                    verified_live_url = None
                                    error = f"Resolved outbound target to {outbound_kind} page, not a verified application target"
                        else:
                            status = "research_needed"
                            verified_live_url = None
                            error = f"Resolved to {page_kind} page, not a verified application target"
                    else:
                        status = "candidate"
                        verified_live_url = None
        except Exception as exc:
            logger.error("URL verification failed for scholarship %s: %s", scholarship_id, exc, exc_info=True)
            status = "candidate"
            error = str(exc)

        if session_state and status in {"login_required", "research_needed"} and resolved_application_url:
            try:
                authenticated_page = await self._fetch_page_with_session(
                    resolved_application_url,
                    source_name,
                )
                authenticated_url = str(authenticated_page.get("url") or resolved_application_url)
                authenticated_html = str(authenticated_page.get("html") or "")
                authenticated_info = classify_page(authenticated_url, authenticated_html, source_name)
                authenticated_kind = str(authenticated_info["page_kind"])
                final_page_kind = authenticated_kind
                if authenticated_kind in {"application", "review"}:
                    status = "verified"
                    verified_live_url = authenticated_url
                    error = None
                    manual_handoff = not self._url_uses_source_session(authenticated_url, source_name)
                elif authenticated_kind == "confirmation":
                    status = "verified"
                    verified_live_url = authenticated_url
                    error = None
                    manual_handoff = not self._url_uses_source_session(authenticated_url, source_name)
                elif authenticated_kind == "login":
                    status = "login_required"
                    verified_live_url = None
                    error = "Authenticated navigation required"
                elif authenticated_kind in {"listing", "detail", "unknown"}:
                    outbound_url = extract_application_link(authenticated_url, authenticated_html, source_name)
                    if outbound_url and outbound_url != authenticated_url:
                        resolved_application_url = outbound_url
                        if self._url_uses_source_session(outbound_url, source_name):
                            authenticated_outbound = await self._fetch_page_with_session(outbound_url, source_name)
                            outbound_final_url = str(authenticated_outbound.get("url") or outbound_url)
                            outbound_html = str(authenticated_outbound.get("html") or "")
                        else:
                            async with httpx.AsyncClient(
                                timeout=15,
                                follow_redirects=True,
                                verify=env_truthy("SCOUTSCHOLAR_ALLOW_INSECURE_TLS", default=False),
                            ) as client:
                                outbound_response = await client.get(outbound_url, headers={"User-Agent": "Mozilla/5.0"})
                                outbound_final_url = str(outbound_response.url)
                                outbound_html = outbound_response.text
                        outbound_info = classify_page(outbound_final_url, outbound_html, source_name)
                        outbound_kind = str(outbound_info["page_kind"])
                        final_page_kind = outbound_kind
                        if outbound_kind in {"application", "review"}:
                            status = "verified"
                            verified_live_url = outbound_final_url
                            error = None
                            manual_handoff = not self._url_uses_source_session(outbound_final_url, source_name)
                        elif outbound_kind == "confirmation":
                            status = "verified"
                            verified_live_url = outbound_final_url
                            error = None
                            manual_handoff = not self._url_uses_source_session(outbound_final_url, source_name)
            except Exception as exc:
                logger.warning("Authenticated page fetch failed for source %s: %s", source_name, exc, exc_info=True)
                self._mark_source_session_failed(source_name, str(exc))
                error = error or str(exc)

        current_url = verified_live_url or resolved_application_url or chosen
        platform_step = self._resolve_platform_step(
            source_name=source_name,
            url_status=status,
            page_kind=final_page_kind,
            current_url=current_url,
            manual_handoff=manual_handoff and bool(current_url),
        )

        update_scholarship_urls(
            scholarship_id,
            verified_live_url=verified_live_url,
            url_status=status,
            url_http_status=http_status,
            url_error=error,
            detail_url=detail_url,
            application_url=resolved_application_url,
        )
        return {
            "listing_url": listing_url,
            "detail_url": detail_url,
            "application_url": resolved_application_url,
            "verified_live_url": verified_live_url,
            "url_status": status,
            "url_http_status": http_status,
            "url_error": error,
            "platform_step": platform_step,
        }

    async def capture_preview(self, scholarship_id: str, url: str, *, source_name: str = "") -> str | None:
        screenshot_dir = self.data_dir / "screenshots"
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        path = screenshot_dir / f"{scholarship_id}.png"
        try:
            from playwright.async_api import async_playwright

            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                session_state = self._load_session_state(source_name)
                context = (
                    await browser.new_context(storage_state=session_state)
                    if session_state
                    else await browser.new_context()
                )
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=20000)
                await page.screenshot(path=str(path), full_page=True)
                await context.close()
                await browser.close()
            return str(path)
        except Exception as exc:  # pragma: no cover - runtime protection
            log_system_event("preview_failed", "Could not capture scholarship preview", {"scholarship_id": scholarship_id, "error": str(exc)})
            return None

    def _load_session_state(self, source_name: str) -> Dict[str, object] | None:
        if not source_name:
            return None
        return load_saved_session(source_name, root_dir=self.data_dir / "sessions")

    async def _fetch_page_with_session(self, url: str, source_name: str) -> Dict[str, str]:
        session_state = self._load_session_state(source_name)
        if not session_state:
            raise RuntimeError(f"No saved session for source: {source_name}")

        from playwright.async_api import async_playwright

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context(storage_state=session_state)
            page = await context.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1500)
            html = await page.content()
            final_url = page.url
            await context.close()
            await browser.close()
        self._mark_source_session_verified(source_name)
        return {"url": final_url, "html": html}

    def _mark_source_session_verified(self, source_name: str) -> None:
        if not source_name:
            return
        upsert_source_connection(
            source_name,
            status="connected",
            last_verified_at=datetime.now(timezone.utc).isoformat(),
            last_error=None,
        )

    def _mark_source_session_failed(self, source_name: str, error: str) -> None:
        if not source_name:
            return
        upsert_source_connection(
            source_name,
            status="reauth_required",
            last_error=error,
        )

    def _source_is_stale(self, config: Dict[str, object], last_run: Dict[str, object] | None, now: datetime) -> bool:
        threshold = self._discovery_threshold(config)
        if last_run is None or last_run.get("last_scraped_at") is None:
            return True
        return now - last_run["last_scraped_at"] >= threshold

    def _discovery_threshold(self, config: Dict[str, object]) -> timedelta:
        schedule = str(config.get("schedule", "daily"))
        scrape_method = str(config.get("scrape_method", "http"))
        login_required = bool(config.get("login_required", False))

        if schedule == "daily":
            return timedelta(minutes=45 if scrape_method == "http" else 75)

        if schedule == "weekly":
            if login_required:
                return timedelta(hours=2)
            return timedelta(hours=4 if scrape_method == "http" else 6)

        return timedelta(hours=2)

    def _facts_as_records(self, fact_map: Dict[str, object]) -> List[Dict[str, object]]:
        return [
            {"key": key, "value": value, "category": "derived"}
            for key, value in fact_map.items()
        ]

    def _background_browser_enabled(self) -> bool:
        return env_truthy("SCOUTSCHOLAR_ALLOW_BACKGROUND_BROWSER", default=False)

    def _field_discovery_enabled(self) -> bool:
        return env_truthy("SCOUTSCHOLAR_FIELD_DISCOVERY_ENABLED", default=True)

    def _story_source_texts(self, candidates: List[Dict[str, object]]) -> List[str]:
        source_texts: List[str] = []
        for candidate in candidates:
            source_path = candidate.get("source_path")
            if not source_path:
                continue
            path = Path(str(source_path))
            if path.exists():
                source_texts.append(path.read_text())
        return source_texts

    def _looks_closed(self, html: str) -> bool:
        lowered = html.lower()
        return any(marker in lowered for marker in ["application closed", "scholarship closed", "deadline has passed"])

    def _url_uses_source_session(self, url: str, source_name: str) -> bool:
        host = urlparse(url).netloc.lower()
        if source_name == "scholarships360":
            return host.endswith("scholarships360.org")
        if source_name == "bold_org":
            return host.endswith("bold.org")
        if source_name == "fastweb":
            return host.endswith("fastweb.com")
        return False


def run_scheduled(config: dict | None = None):
    """Run the supervisor on a fixed schedule.

    Environment variables:
    - SCOUTSCHOLAR_TICK_INTERVAL: seconds between ticks (default: 300 = 5 min)
    - SCOUTSCHOLAR_SCRAPE_INTERVAL: ticks between scrape cycles (default: 12 = every hour)
    - SCOUTSCHOLAR_MAX_TICKS: max ticks before shutdown (default: 0 = unlimited)
    """
    global _shutdown_requested
    _shutdown_requested = False
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    tick_interval = int(os.environ.get("SCOUTSCHOLAR_TICK_INTERVAL", "300"))
    scrape_interval = int(os.environ.get("SCOUTSCHOLAR_SCRAPE_INTERVAL", "12"))
    max_ticks = int(os.environ.get("SCOUTSCHOLAR_MAX_TICKS", "0"))

    tick_count = 0
    source_dir = Path(os.environ.get("SCOUTSCHOLAR_SOURCE_DIR", "source_configs"))
    profile_path = Path(os.environ.get("PROFILE_SUMMARY_PATH", "00-Profile/profile-summary.md"))
    essay_dir = Path(os.environ.get("SCOUTSCHOLAR_ESSAY_DIR", "obsidian-vault"))
    data_dir = Path(os.environ.get("SCOUTSCHOLAR_DATA_DIR", "data"))

    supervisor = SupervisorService(
        source_dir=source_dir,
        profile_path=profile_path,
        essay_dir=essay_dir,
        data_dir=data_dir,
        tick_seconds=tick_interval,
    )

    logger.info(f"Supervisor scheduler started: tick={tick_interval}s, scrape_every={scrape_interval} ticks")

    while not _shutdown_requested:
        tick_count += 1
        if max_ticks > 0 and tick_count > max_ticks:
            logger.info(f"Reached max ticks ({max_ticks}), shutting down")
            break

        force_scrape = (tick_count % scrape_interval == 0)

        try:
            logger.info(f"Tick {tick_count} (force_scrape={force_scrape})")
            asyncio.run(supervisor.run_tick(force_scrape=force_scrape))
        except Exception as e:
            logger.error(f"Tick {tick_count} failed: {e}", exc_info=True)

        if _shutdown_requested:
            break

        logger.info(f"Tick {tick_count} complete, sleeping {tick_interval}s")
        time.sleep(tick_interval)

    logger.info("Supervisor scheduler stopped")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    run_scheduled()
