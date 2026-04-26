# browser-use/submitter.py
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
import re

from browser_runtime import build_browser_kwargs
from model_router import browser_model_candidates, build_llm, env_truthy
from runtime_paths import runtime_screenshot_dir
from repositories import has_recent_submission, record_submission_audit_log

logger = logging.getLogger(__name__)


def _format_submission_packet(packet: dict) -> str:
    lines = [f"Scholarship: {packet.get('scholarship_title', 'Unknown scholarship')}"]

    essay_prompt = packet.get("essay_prompt")
    if essay_prompt:
        lines.append(f"Essay prompt: {essay_prompt}")

    fields = packet.get("fields") or []
    lines.append("Known application fields:")
    for field in fields:
        value = str(field.get("value") or "").strip()
        if not value:
            continue
        field_name = str(field.get("field_name") or "unknown")
        source_type = str(field.get("source_type") or "unknown")
        lines.append(f"- {field_name}: {value} [{source_type}]")

    documents = packet.get("documents") or []
    if documents:
        lines.append("Approved document files:")
        for document in documents:
            document_type = str(document.get("document_type") or "document")
            filename = str(document.get("filename") or "unknown")
            path = str(document.get("path") or "").strip()
            if not path:
                continue
            lines.append(f"- {document_type}: {filename} ({path})")

    draft_content = str(packet.get("draft_content") or "").strip()
    if draft_content:
        lines.append("")
        lines.append("Draft essay/content:")
        lines.append(draft_content[:5000])

    return "\n".join(lines)


def _source_specific_submit_rules(source_name: str, scholarship_title: str) -> str:
    lowered_source = source_name.strip().lower()
    title = scholarship_title.strip() or "this scholarship"

    if lowered_source == "scholarships360":
        return (
            f"Platform safety rules for Scholarships360:\n"
            f"- Only submit from the scholarship-specific review page for {title}.\n"
            "- If you are still on a login page, generic dashboard shell, or any step that still asks for answers/uploads, stop and report it.\n"
            "- Verify the heading or summary still matches the intended scholarship before any final submit click.\n"
        )

    if lowered_source == "bold_org":
        return (
            f"Platform safety rules for Bold.org:\n"
            f"- Only finalize from the final review step for {title}.\n"
            "- Do not click generic Join, Create Account, onboarding, or profile-completion buttons.\n"
            "- If the page is still collecting answers or profile data, stop and report it instead of submitting.\n"
        )

    if lowered_source == "fastweb":
        return (
            "Platform safety rules for Fastweb:\n"
            "- Fastweb is a lead source. Continue only if you are on the provider website or the exact scholarship application flow, not Fastweb login/signup/profile pages.\n"
            "- If the application remains on Fastweb without a real scholarship-specific review or provider target, stop and report it.\n"
        )

    return ""


def _build_task_prompt(
    submission_url: str,
    packet_text: str,
    *,
    finalize_submission: bool,
    source_name: str = "",
    scholarship_title: str = "",
) -> str:
    submission_rule = (
        "5. Click the final submit button only after the form is complete, then capture the confirmation state.\n"
        "6. Return a summary of fields filled, any fields that could not be completed, and whether confirmation was reached.\n\n"
    ) if finalize_submission else (
        "5. Do NOT click the final submit button — stop at the review/confirmation page.\n"
        "6. Return a summary of fields filled and any fields that could not be completed.\n\n"
    )

    return (
        f"Navigate to {submission_url} and fill out the scholarship application form.\n\n"
        "Rules:\n"
        "1. Fill all required fields using the structured application packet provided below.\n"
        "2. Do NOT fabricate any personal information. If a required field has no matching data, skip it and note it.\n"
        "3. If the form requests a document upload and a matching approved document file is listed, upload that exact local file.\n"
        "4. Wait 2-8 seconds between each interaction (randomized).\n"
        + submission_rule
        + _source_specific_submit_rules(source_name, scholarship_title)
        + f"Structured application packet:\n{packet_text}"
    )


def _looks_like_review_step(url: str, html: str, *, source_name: str = "") -> bool:
    lowered_url = url.lower()
    lowered_html = re.sub(r"\s+", " ", html.lower())

    if source_name == "scholarships360":
        return (
            "dashboard/scholarships/" in lowered_url
            and (
                "/review" in lowered_url
                or "review your application" in lowered_html
                or ("submit application" in lowered_html and "application submitted" not in lowered_html)
            )
            and "your application has been submitted" not in lowered_html
            and "under review" not in lowered_html
        )

    if source_name == "bold_org":
        return (
            "bold.org" in lowered_url
            and (
                "/review" in lowered_url
                or "review your application" in lowered_html
                or "final review" in lowered_html
            )
            and "your application has been submitted" not in lowered_html
        )

    if source_name == "fastweb":
        return "review your answers" in lowered_html or "review application" in lowered_html

    return False


def _extract_confirmation_reference(url: str, html: str) -> str | None:
    """Try to pull a submission/reference ID from the confirmation page."""
    import re as _re
    # URL path segment like /confirmation/ABC123 or ?ref=ABC123 or ?id=123
    url_patterns = [
        r"/confirmation/([A-Za-z0-9_-]{4,})",
        r"/submitted/([A-Za-z0-9_-]{4,})",
        r"[?&]ref=([A-Za-z0-9_-]{4,})",
        r"[?&]application_id=([A-Za-z0-9_-]{4,})",
        r"[?&]submission_id=([A-Za-z0-9_-]{4,})",
    ]
    for pattern in url_patterns:
        m = _re.search(pattern, url, _re.IGNORECASE)
        if m:
            return m.group(1)

    # HTML body markers: "Application ID: ABC123", "Reference #: 12345", "Confirmation: XYZ"
    html_patterns = [
        r"application\s+(?:id|number|#)[:\s]+([A-Za-z0-9_-]{4,})",
        r"confirmation\s+(?:id|number|#|code)[:\s]+([A-Za-z0-9_-]{4,})",
        r"reference\s+(?:id|number|#|code)[:\s]+([A-Za-z0-9_-]{4,})",
        r"submission\s+(?:id|number|#)[:\s]+([A-Za-z0-9_-]{4,})",
        r"your\s+id[:\s]+([A-Za-z0-9_-]{4,})",
    ]
    lowered = _re.sub(r"\s+", " ", html.lower())
    for pattern in html_patterns:
        m = _re.search(pattern, lowered)
        if m:
            return m.group(1).upper()

    return None


def _looks_like_submission_confirmation(url: str, html: str, *, source_name: str = "") -> bool:
    lowered_url = url.lower()
    lowered_html = re.sub(r"\s+", " ", html.lower())
    if _looks_like_review_step(url, html, source_name=source_name):
        return False

    url_markers = ("confirmation", "submitted", "success", "thank-you", "thank_you", "complete")
    html_markers = (
        "application submitted",
        "thank you for applying",
        "submission received",
        "application received",
        "your application has been submitted",
        "thanks for applying",
    )
    if any(marker in lowered_url for marker in url_markers) or any(marker in lowered_html for marker in html_markers):
        return True

    if source_name == "scholarships360":
        return "under review" in lowered_html and "dashboard/scholarships/" in lowered_url

    if source_name == "bold_org":
        return "you're all set" in lowered_html or "you are all set" in lowered_html

    return False


def _get_submitter_llm(candidate: str | None = None):
    """LLM for Browser-Use form submission using the cloud-primary route with local fallback last."""
    for candidate_name in ([candidate] if candidate else browser_model_candidates(task="agent", budget_tier="cheap")):
        try:
            return build_llm(candidate_name, temperature=0)
        except Exception:
            logger.warning("Failed to build submitter LLM from candidate %s", candidate_name, exc_info=True)
            continue

    raise RuntimeError(
        "No LLM available for Browser-Use submitter. "
        "Set BROWSER_USE_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY, OPENROUTER_API_KEY, MODELSTUDIO_API_KEY, MINIMAX_API_KEY, or enable the local MLX fallback."
    )


def _build_browser_kwargs(*, headless: bool, storage_state: dict | None = None) -> dict:
    return build_browser_kwargs(headless, storage_state)


def _stable_gemini_model(raw_model: str, *, lite: bool) -> str:
    lowered = raw_model.strip().lower()
    if "2.0-flash-lite" in lowered:
        return "gemini-2.5-flash-lite"
    if "preview" in lowered:
        return "gemini-2.5-flash-lite" if lite else "gemini-2.5-flash"
    return raw_model


def _build_submission_audit_payload(submission_packet: dict) -> tuple[list[dict], list[dict], list[dict]]:
    field_provenance = [
        {
            "field_name": field.get("field_name"),
            "value": field.get("value"),
            "source_type": field.get("source_type"),
            "source_reference": field.get("source_reference"),
            "confidence": field.get("confidence"),
        }
        for field in (submission_packet.get("fields") or [])
    ]
    inferred_fields = [
        field
        for field in field_provenance
        if str(field.get("source_type") or "").lower() in {"inferred", "derived", "llm", "heuristic"}
    ]
    uploaded_documents = [
        {
            "document_type": document.get("document_type"),
            "filename": document.get("filename"),
            "path": document.get("path"),
            "autonomous_upload_allowed": document.get("autonomous_upload_allowed"),
        }
        for document in (submission_packet.get("documents") or [])
    ]
    return field_provenance, inferred_fields, uploaded_documents


async def run_submitter(
    submission_url: str,
    submission_packet: dict,
    scholarship_id: str,
    *,
    storage_state: dict | None = None,
    finalize_submission: bool = False,
    submission_id: str | None = None,
) -> dict:
    """Use Browser-Use to fill a scholarship form and optionally finalize submission."""
    # ── Deduplication guard (item 6) ──────────────────────────────────────────
    if has_recent_submission(submission_url, days=30):
        return {
            "status": "duplicate",
            "error_message": "A submission to this URL already exists within the past 30 days.",
            "screenshot_path": None,
            "metadata": {"duplicate_check": True, "submission_url": submission_url},
        }

    from browser_use import Agent, Browser

    headless = env_truthy("BROWSER_USE_HEADLESS", default=True)
    screenshot_dir = runtime_screenshot_dir()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    screenshot_path = screenshot_dir / f"{scholarship_id}_{timestamp}.png"

    packet_text = _format_submission_packet(submission_packet)
    source_name = str(submission_packet.get("source_name") or "")
    scholarship_title = str(submission_packet.get("scholarship_title") or "")

    task_prompt = _build_task_prompt(
        submission_url,
        packet_text,
        finalize_submission=finalize_submission,
        source_name=source_name,
        scholarship_title=scholarship_title,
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

    browser = Browser(**_build_browser_kwargs(headless=headless, storage_state=storage_state))
    agent = Agent(task=task_prompt, llm=llm, browser=browser, max_actions_per_step=10)

    try:
        result = await agent.run(max_steps=30)

        # Screenshot final state
        saved_path = None
        final_url = submission_url
        confirmation_detected = False
        confirmation_reference = None
        final_html = ""
        try:
            page = await browser.get_current_page()
            final_url = page.url
            final_html = await page.content()
            confirmation_detected = _looks_like_submission_confirmation(
                final_url,
                final_html,
                source_name=source_name,
            )
            if confirmation_detected:
                confirmation_reference = _extract_confirmation_reference(final_url, final_html)
            await page.screenshot(path=str(screenshot_path))
            saved_path = str(screenshot_path)
        except Exception:
            logger.warning("Failed to capture final screenshot for %s", scholarship_id, exc_info=True)

        await browser.close()

        if confirmation_detected:
            field_provenance, inferred_fields, uploaded_documents = _build_submission_audit_payload(submission_packet)
            record_submission_audit_log(
                scholarship_id=scholarship_id,
                field_provenance=field_provenance,
                inferred_fields=inferred_fields,
                uploaded_documents=uploaded_documents,
                final_url=final_url,
                screenshot_path=saved_path,
                submitted_at=datetime.now(timezone.utc).isoformat(),
                metadata={
                    "steps_taken": len(result.history) if hasattr(result, "history") else 0,
                    "final_submit_authorized": finalize_submission,
                    "confirmation_detected": confirmation_detected,
                    "confirmation_reference": confirmation_reference,
                },
            )

        determined_status = "submitted" if finalize_submission and confirmation_detected else "pending_review"
        return {
            "status": determined_status,
            "screenshot_path": saved_path,
            "confirmation_url": final_url if confirmation_detected else None,
            "confirmation_reference": confirmation_reference,
            "metadata": {
                "steps_taken": len(result.history) if hasattr(result, "history") else 0,
                "final_url": final_url,
                "final_submit_authorized": finalize_submission,
                "confirmation_detected": confirmation_detected,
                "confirmation_reference": confirmation_reference,
            },
        }

    except Exception as e:
        logger.error("Submitter failed for scholarship %s: %s", scholarship_id, e, exc_info=True)
        try:
            await browser.close()
        except Exception:
            logger.warning("Failed to close browser after submitter error for %s", scholarship_id, exc_info=True)
        return {
            "status": "failed",
            "error_message": str(e),
            "screenshot_path": None,
            "metadata": {},
        }
