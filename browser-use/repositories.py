from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from db import execute, execute_values, fetch_all, fetch_one
from session_store import derive_connection_status
from statuses import PrepStatus


def normalize_title(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


# UTM and tracking params to strip before fingerprinting
_TRACKING_PARAMS = frozenset({
    "utm", "utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term",
    "utm_id", "utm_referrer", "ref", "referral", "fbclid", "gclid",
    "msclkid", "hsa_acc", "hsa_cam", "hsa_grp", "hsa_ad", "hsa_src",
    "mc_cid", "mc_eid",
})


def canonicalize_url(url: str | None) -> str:
    """Strip UTM/tracking query params and trailing slashes for dedup fingerprinting."""
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.query:
        qs = parse_qs(parsed.query, keep_blank_values=True)
        cleaned = {k: v for k, v in qs.items() if k.lower() not in _TRACKING_PARAMS}
        new_query = urlencode(cleaned, doseq=True)
    else:
        new_query = ""
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", new_query, ""))


def normalize_target_url(target_url: str | None) -> str:
    if not target_url:
        return ""
    return canonicalize_url(target_url)


def canonical_scholarship_fingerprint(*, title: str, sponsor: str | None, target_url: str | None, deadline: str | None) -> str:
    normalized_url = normalize_target_url(target_url)
    normalized_title = normalize_title(title)
    normalized_sponsor = normalize_title(sponsor or "")
    return hashlib.sha256(f"{normalized_sponsor}|{normalized_title}|{normalized_url}|{deadline or ''}".encode()).hexdigest()


def _normalized_deadline(value: object) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def log_system_event(event_type: str, message: str, metadata: Dict[str, object] | None = None) -> None:
    execute(
        "INSERT INTO system_events (event_type, message, metadata) VALUES (%s, %s, %s)",
        (event_type, message, json.dumps(metadata or {})),
    )


def replace_fact_ledger(records: Iterable[Dict[str, object]]) -> None:
    execute("DELETE FROM fact_ledger")
    rows = [
        (
            record["key"],
            str(record["value"]) if not isinstance(record["value"], (dict, list, bool)) else None,
            json.dumps(record["value"]) if isinstance(record["value"], (dict, list, bool)) else None,
            record["category"],
            record["source_path"],
            record["source_reference"],
            float(record.get("confidence", 1.0)),
        )
        for record in records
    ]
    execute_values(
        """
        INSERT INTO fact_ledger (key, value_text, value_json, category, source_path, source_reference, confidence)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        rows,
    )


def replace_answer_bank(entries: Iterable[Dict[str, object]]) -> None:
    execute("DELETE FROM answer_bank_entries")
    rows = [
        (
            entry["theme"],
            entry["source_path"],
            entry.get("story_summary"),
            json.dumps(entry.get("story_beats", [])),
            entry.get("outcome"),
            json.dumps(entry.get("facts_used", [])),
            json.dumps(entry.get("style_notes", [])),
            entry["excerpt"],
            json.dumps(entry.get("tags", [])),
        )
        for entry in entries
    ]
    execute_values(
        """
        INSERT INTO answer_bank_entries (
            theme, source_path, story_summary, story_beats, outcome, facts_used, style_notes, excerpt, tags
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        rows,
    )


def fetch_fact_map() -> Dict[str, object]:
    records = fetch_all("SELECT key, COALESCE(value_json, to_jsonb(value_text)) AS value FROM fact_ledger")
    fact_map: Dict[str, object] = {}
    for record in records:
        value = record["value"]
        if isinstance(value, str):
            fact_map[record["key"]] = value
        elif isinstance(value, dict) and value.get("value") is not None:
            fact_map[record["key"]] = value["value"]
        else:
            fact_map[record["key"]] = value
    return fact_map


def list_answer_bank() -> List[Dict[str, object]]:
    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT
                theme,
                source_path,
                story_summary,
                story_beats,
                outcome,
                facts_used,
                style_notes,
                excerpt,
                tags
            FROM answer_bank_entries
            """
        )
    ]


def list_source_configs(config_dir: Path) -> List[Dict[str, object]]:
    configs: List[Dict[str, object]] = []
    for path in sorted(config_dir.glob("*.json")):
        configs.append(json.loads(path.read_text()))
    return configs


def upsert_source_connection(
    source_name: str,
    *,
    status: str,
    session_path: str | None = None,
    connected_at=None,
    expires_at=None,
    last_verified_at=None,
    last_error: str | None = None,
    metadata: Dict[str, object] | None = None,
) -> Dict[str, object]:
    row = fetch_one(
        """
        INSERT INTO source_connections (
            source_name, status, session_path, connected_at, expires_at, last_verified_at, last_error, metadata
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (source_name) DO UPDATE SET
            status = EXCLUDED.status,
            session_path = COALESCE(EXCLUDED.session_path, source_connections.session_path),
            connected_at = COALESCE(EXCLUDED.connected_at, source_connections.connected_at),
            expires_at = EXCLUDED.expires_at,
            last_verified_at = COALESCE(EXCLUDED.last_verified_at, source_connections.last_verified_at),
            last_error = EXCLUDED.last_error,
            metadata = COALESCE(EXCLUDED.metadata, source_connections.metadata),
            updated_at = NOW()
        RETURNING *
        """,
        (
            source_name,
            status,
            session_path,
            connected_at,
            expires_at,
            last_verified_at,
            last_error,
            json.dumps(metadata or {}),
        ),
    )
    return dict(row)


def get_source_connection(source_name: str) -> Dict[str, object] | None:
    row = fetch_one("SELECT * FROM source_connections WHERE source_name = %s", (source_name,))
    return dict(row) if row else None


def list_source_connections() -> List[Dict[str, object]]:
    return [dict(row) for row in fetch_all("SELECT * FROM source_connections ORDER BY source_name ASC")]


def list_source_connection_status(config_dir: Path) -> List[Dict[str, object]]:
    config_map = {config["name"]: config for config in list_source_configs(config_dir)}
    rows = {row["source_name"]: row for row in list_source_connections()}
    statuses: List[Dict[str, object]] = []

    for source_name, config in config_map.items():
        connection = rows.get(source_name)
        status = derive_connection_status(connection)
        statuses.append(
            {
                "source_name": source_name,
                "login_required": bool(config.get("login_required", False)),
                "supports_auth": bool(config.get("login_required", False) or config.get("supports_auth") or config.get("connect_url")),
                "enabled": bool(config.get("enabled", True)),
                "status": status,
                "connected_at": connection.get("connected_at") if connection else None,
                "expires_at": connection.get("expires_at") if connection else None,
                "last_verified_at": connection.get("last_verified_at") if connection else None,
                "last_error": connection.get("last_error") if connection else None,
                "session_path": connection.get("session_path") if connection else None,
            }
        )

    return statuses


def source_last_run(source_name: str):
    return fetch_one(
        """
        SELECT source_name, last_scraped_at, items_found, new_items, status
        FROM source_tracking
        WHERE source_name = %s
        ORDER BY last_scraped_at DESC
        LIMIT 1
        """,
        (source_name,),
    )


def upsert_scholarships(items: Iterable[Dict[str, object]], source_name: str) -> int:
    created = 0
    for item in items:
        listing_url = item.get("listing_url") or item.get("source_url")
        detail_url = item.get("detail_url") or listing_url
        application_url = item.get("application_url") or item.get("source_url") or detail_url
        deadline_value = _normalized_deadline(item.get("deadline"))
        fingerprint = canonical_scholarship_fingerprint(
            title=str(item.get("title", "Unknown")),
            sponsor=str(item.get("sponsor") or ""),
            target_url=str(application_url or detail_url or listing_url or item.get("source_url") or ""),
            deadline=deadline_value.isoformat() if deadline_value else None,
        )
        before = fetch_one("SELECT id FROM scholarships WHERE fingerprint = %s", (fingerprint,))
        scholarship_status = PrepStatus.EXPIRED if deadline_value and deadline_value < date.today() else PrepStatus.DISCOVERED
        execute(
            """
            INSERT INTO scholarships (
                fingerprint, title, source, source_url, listing_url, detail_url, application_url,
                amount, deadline, description, eligibility, essay_prompt, word_limit, category, status, url_status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (fingerprint) DO UPDATE SET
                title = EXCLUDED.title,
                source = EXCLUDED.source,
                source_url = EXCLUDED.source_url,
                listing_url = EXCLUDED.listing_url,
                detail_url = EXCLUDED.detail_url,
                application_url = EXCLUDED.application_url,
                amount = EXCLUDED.amount,
                deadline = EXCLUDED.deadline,
                description = EXCLUDED.description,
                eligibility = EXCLUDED.eligibility,
                essay_prompt = EXCLUDED.essay_prompt,
                word_limit = EXCLUDED.word_limit,
                category = EXCLUDED.category,
                status = CASE
        WHEN EXCLUDED.deadline IS NOT NULL AND EXCLUDED.deadline < CURRENT_DATE THEN %s
        WHEN scholarships.status = %s AND (EXCLUDED.deadline IS NULL OR EXCLUDED.deadline >= CURRENT_DATE) THEN %s
                    ELSE scholarships.status
                END,
                url_status = CASE
                    WHEN scholarships.verified_live_url IS NOT NULL THEN scholarships.url_status
                    ELSE EXCLUDED.url_status
                END,
                updated_at = NOW()
            """,
        (
            fingerprint,
            item.get("title", "Unknown"),
            source_name,
            item.get("source_url") or listing_url,
            listing_url,
            detail_url,
            application_url,
            item.get("amount"),
            item.get("deadline"),
            item.get("description"),
            item.get("eligibility"),
            item.get("essay_prompt"),
            item.get("word_limit"),
            item.get("category", "general"),
            scholarship_status,
            item.get("url_status", "candidate"),
            PrepStatus.EXPIRED,
            PrepStatus.EXPIRED,
            PrepStatus.DISCOVERED,
        ),
        )
        if before is None:
            created += 1
    return created


def record_source_run(source_name: str, items_found: int, new_items: int, status: str = "ok", error_message: str | None = None) -> None:
    execute(
        """
        INSERT INTO source_tracking (source_name, last_scraped_at, items_found, new_items, status, error_message)
        VALUES (%s, NOW(), %s, %s, %s, %s)
        """,
        (source_name, items_found, new_items, status, error_message),
    )


def update_scholarship_evaluation(
    scholarship_id: str,
    *,
    score: float,
    reasons: List[str],
    status: str = "scored",
) -> None:
    execute(
        """
        UPDATE scholarships
        SET score = %s,
            score_reasons = %s,
            status = %s,
            updated_at = NOW()
        WHERE id = %s
        """,
        (score, json.dumps(reasons), status, scholarship_id),
    )


def update_scholarship_urls(
    scholarship_id: str,
    *,
    verified_live_url: str | None,
    url_status: str,
    url_http_status: int | None = None,
    url_error: str | None = None,
    detail_url: str | None = None,
    application_url: str | None = None,
) -> None:
    execute(
        """
        UPDATE scholarships
        SET verified_live_url = %s,
            url_status = %s,
            url_http_status = %s,
            url_last_checked_at = NOW(),
            url_error = %s,
            detail_url = COALESCE(%s, detail_url),
            application_url = COALESCE(%s, application_url),
            updated_at = NOW()
        WHERE id = %s
        """,
        (verified_live_url, url_status, url_http_status, url_error, detail_url, application_url, scholarship_id),
    )


def list_scholarships_for_processing(limit: int = 25) -> List[Dict[str, object]]:
    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT s.*
            FROM scholarships s
            LEFT JOIN application_preparations ap ON ap.scholarship_id = s.id
        WHERE s.status <> %s
        AND (s.deadline IS NULL OR s.deadline >= CURRENT_DATE)
        AND (ap.id IS NULL OR ap.status IN ('new','needs_qualification','qualified','preparing_fields','preparing_essay'))
        ORDER BY s.created_at DESC
        LIMIT %s
        """,
        (PrepStatus.EXPIRED, limit),
        )
    ]


def upsert_preparation(
    scholarship_id: str,
    *,
    status: str,
    tier: str | None,
    priority_score: float,
    needs_review: bool,
    blocker_reason: str | None,
    qualification_data: Dict[str, object],
    review_summary: Dict[str, object],
    essay_status: str,
    essay_draft_id: str | None,
    current_url: str | None,
    screenshot_paths: list[str],
    platform_step: str | None = None,
    review_reached_at: str | None = None,
    confirmation_reached_at: str | None = None,
) -> str:
    row = fetch_one(
        """
        INSERT INTO application_preparations (
            scholarship_id, status, tier, priority_score, needs_review, blocker_reason,
            qualification_data, review_summary, essay_status, essay_draft_id, current_url, screenshot_paths,
            platform_step, review_reached_at, confirmation_reached_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (scholarship_id) DO UPDATE SET
            status = EXCLUDED.status,
            tier = EXCLUDED.tier,
            priority_score = EXCLUDED.priority_score,
            needs_review = EXCLUDED.needs_review,
            blocker_reason = EXCLUDED.blocker_reason,
            qualification_data = EXCLUDED.qualification_data,
            review_summary = EXCLUDED.review_summary,
            essay_status = EXCLUDED.essay_status,
            essay_draft_id = EXCLUDED.essay_draft_id,
            current_url = EXCLUDED.current_url,
            screenshot_paths = EXCLUDED.screenshot_paths,
            platform_step = EXCLUDED.platform_step,
            review_reached_at = COALESCE(application_preparations.review_reached_at, EXCLUDED.review_reached_at),
            confirmation_reached_at = COALESCE(application_preparations.confirmation_reached_at, EXCLUDED.confirmation_reached_at),
            updated_at = NOW()
        RETURNING id
        """,
        (
            scholarship_id,
            status,
            tier,
            priority_score,
            needs_review,
            blocker_reason,
            json.dumps(qualification_data),
            json.dumps(review_summary),
            essay_status,
            essay_draft_id,
            current_url,
            json.dumps(screenshot_paths),
            platform_step,
            review_reached_at,
            confirmation_reached_at,
        ),
    )
    return str(row["id"])


def record_browser_run(
    *,
    source_name: str,
    scholarship_id: str,
    phase: str | None,
    status: str,
    current_url: str | None,
    details: Dict[str, object] | None = None,
    preparation_id: str | None = None,
    screenshot_path: str | None = None,
) -> str:
    row = fetch_one(
        """
        INSERT INTO browser_runs (
            preparation_id, scholarship_id, source_name, phase, current_url, details,
            source, status, last_url, last_action, screenshot_path, metadata
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            preparation_id,
            scholarship_id,
            source_name,
            phase,
            current_url,
            json.dumps(details or {}),
            source_name,
            status,
            current_url,
            phase,
            screenshot_path,
            json.dumps(details or {}),
        ),
    )
    return str(row["id"])


def record_submission_audit_log(
    *,
    scholarship_id: str,
    field_provenance: list[Dict[str, object]],
    inferred_fields: list[Dict[str, object]],
    uploaded_documents: list[Dict[str, object]],
    final_url: str | None,
    screenshot_path: str | None,
    submitted_at: str | None = None,
    preparation_id: str | None = None,
    metadata: Dict[str, object] | None = None,
) -> str:
    row = fetch_one(
        """
        INSERT INTO submission_audit_logs (
            scholarship_id, preparation_id, field_provenance, inferred_fields, uploaded_documents,
            final_url, screenshot_path, submitted_at, metadata
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(%s, NOW()), %s)
        RETURNING id
        """,
        (
            scholarship_id,
            preparation_id,
            json.dumps(field_provenance),
            json.dumps(inferred_fields),
            json.dumps(uploaded_documents),
            final_url,
            screenshot_path,
            submitted_at,
            json.dumps(metadata or {}),
        ),
    )
    return str(row["id"])


def list_submission_audit_logs(scholarship_id: str | None = None) -> List[Dict[str, object]]:
    if scholarship_id:
        return [
            dict(row)
            for row in fetch_all(
                """
                SELECT *
                FROM submission_audit_logs
                WHERE scholarship_id = %s
                ORDER BY created_at DESC
                """,
                (scholarship_id,),
            )
        ]
    return [dict(row) for row in fetch_all("SELECT * FROM submission_audit_logs ORDER BY created_at DESC")]


def merge_preparation_fields(existing_fields: Iterable[Dict[str, object]], incoming_fields: Iterable[Dict[str, object]]) -> tuple[list[Dict[str, object]], list[str]]:
    protected_sources = {"human_override", "human_verified"}
    existing_map = {str(field["field_name"]): dict(field) for field in existing_fields}
    incoming_list = [dict(field) for field in incoming_fields]

    merged: list[Dict[str, object]] = []
    incoming_names = {str(field["field_name"]) for field in incoming_list}

    for field in incoming_list:
        field_name = str(field["field_name"])
        existing = existing_map.get(field_name)
        if existing and str(existing.get("source_type") or "") in protected_sources:
            continue
        merged.append(field)

    stale = [
        field_name
        for field_name, existing in existing_map.items()
        if field_name not in incoming_names and str(existing.get("source_type") or "") not in protected_sources
    ]

    return merged, stale


def replace_preparation_fields(preparation_id: str, fields: Iterable[Dict[str, object]]) -> None:
    existing_fields = [
        dict(row)
        for row in fetch_all(
            """
            SELECT field_name, source_type
            FROM application_fields
            WHERE preparation_id = %s
            """,
            (preparation_id,),
        )
    ]
    merged_fields, stale_field_names = merge_preparation_fields(existing_fields, fields)

    if stale_field_names:
        execute(
            """
            DELETE FROM application_fields
            WHERE preparation_id = %s
              AND field_name = ANY(%s)
            """,
            (preparation_id, stale_field_names),
        )

    rows = [
        (
            preparation_id,
            field["field_name"],
            field.get("label", field["field_name"]),
            str(field.get("value")) if field.get("value") is not None else None,
            field["source_type"],
            field.get("source_reference") or field.get("source_key"),
            float(field.get("confidence", 1.0)),
            bool(field.get("needs_review", False)),
            bool(field.get("required", False)),
            field.get("missing_reason"),
        )
        for field in merged_fields
    ]
    execute_values(
        """
        INSERT INTO application_fields (
            preparation_id, field_name, label, value_text, source_type, source_reference,
            confidence, needs_review, required, missing_reason
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (preparation_id, field_name) DO UPDATE SET
            label = EXCLUDED.label,
            value_text = EXCLUDED.value_text,
            source_type = EXCLUDED.source_type,
            source_reference = EXCLUDED.source_reference,
            confidence = EXCLUDED.confidence,
            needs_review = EXCLUDED.needs_review,
            required = EXCLUDED.required,
            missing_reason = EXCLUDED.missing_reason,
            updated_at = NOW()
        """,
        rows,
    )


def upsert_draft(scholarship_id: str, content: str, word_count: int, model_used: str) -> str:
    current = fetch_one("SELECT COALESCE(MAX(version), 0) AS version FROM drafts WHERE scholarship_id = %s", (scholarship_id,))
    version = int(current["version"]) + 1
    row = fetch_one(
        """
        INSERT INTO drafts (scholarship_id, version, content, word_count, model_used, humanized)
        VALUES (%s, %s, %s, %s, %s, false)
        RETURNING id
        """,
        (scholarship_id, version, content, word_count, model_used),
    )
    return str(row["id"])


def attach_draft_to_preparation(preparation_id: str, draft_id: str) -> None:
    execute(
        "UPDATE application_preparations SET essay_draft_id = %s, updated_at = NOW() WHERE id = %s",
        (draft_id, preparation_id),
    )


def list_recent_system_events(limit: int = 50) -> List[Dict[str, object]]:
    return [dict(row) for row in fetch_all("SELECT * FROM system_events ORDER BY created_at DESC LIMIT %s", (limit,))]


def fetch_supervisor_counts() -> Dict[str, int]:
    scholarship_count = fetch_one("SELECT COUNT(*) AS count FROM scholarships")
    preparation_counts = fetch_all(
        "SELECT status, COUNT(*) AS count FROM application_preparations GROUP BY status"
    )
    result = {
        "scholarship_count": int(scholarship_count["count"]),
    }
    for row in preparation_counts:
        result[str(row["status"])] = int(row["count"])
    return result


def list_pending_preparations(limit: int = 25) -> List[Dict[str, object]]:
    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT
                ap.id AS preparation_id,
                ap.priority_score,
                ap.status,
                ap.essay_status,
COALESCE(
(SELECT AVG((se.metadata->>'rating')::float) FROM system_events se
WHERE se.event_type = 'essay_rating'
AND se.metadata->>'draft_id' = ap.essay_draft_id::text),
CASE WHEN ap.essay_status = 'grounded_ready' THEN 85.0
WHEN ap.essay_status = 'needs_revision' THEN 50.0
ELSE 70.0 END
) AS essay_quality_score,
                s.id AS scholarship_id,
                s.title,
                s.source,
                s.source_url,
                s.application_url,
                s.verified_live_url,
                s.amount,
                s.deadline,
                s.essay_prompt,
                s.eligibility
            FROM application_preparations ap
            JOIN scholarships s ON s.id = ap.scholarship_id
        WHERE ap.status IN ('new','qualified',%s,%s)
        ORDER BY ap.priority_score DESC, ap.updated_at ASC
        LIMIT %s
        """,
        (PrepStatus.PREPARING_FIELDS, PrepStatus.PREPARING_ESSAY, limit),
        )
    ]


def list_approved_preparations(limit: int = 25) -> List[Dict[str, object]]:
    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT
                ap.id AS preparation_id,
                ap.priority_score,
                ap.status,
                ap.essay_status,
                s.id AS scholarship_id,
                s.title,
                s.source,
                s.source_url,
                s.application_url,
                s.verified_live_url,
                s.amount,
                s.deadline,
                s.essay_prompt,
                s.eligibility
            FROM application_preparations ap
            JOIN scholarships s ON s.id = ap.scholarship_id
        WHERE ap.status = %s
        ORDER BY ap.priority_score DESC, ap.updated_at ASC
        LIMIT %s
        """,
        (PrepStatus.APPROVED_TO_SUBMIT, limit),
        )
    ]


def list_retryable_auth_preparations(connected_sources: List[str], limit: int = 25) -> List[Dict[str, object]]:
    if not connected_sources:
        return []

    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT ap.id AS preparation_id, ap.priority_score, s.source
            FROM application_preparations ap
            JOIN scholarships s ON s.id = ap.scholarship_id
            WHERE ap.status = %s
              AND s.source = ANY(%s)
              AND (
                s.url_status = 'login_required'
                OR COALESCE(ap.review_summary->>'blocker_category', '') = 'auth_required'
                OR LOWER(COALESCE(ap.blocker_reason, '')) LIKE '%%login%%'
                OR LOWER(COALESCE(ap.blocker_reason, '')) LIKE '%%auth%%'
                OR LOWER(COALESCE(ap.blocker_reason, '')) LIKE '%%sign in%%'
                OR LOWER(COALESCE(ap.blocker_reason, '')) LIKE '%%session%%'
              )
            ORDER BY ap.priority_score DESC, ap.updated_at ASC
            LIMIT %s
        """,
        (PrepStatus.BLOCKED_ACTION_NEEDED, connected_sources, limit),
        )
    ]


def fetch_preparation(preparation_id: str) -> Dict[str, object] | None:
    row = fetch_one(
        """
        SELECT
            ap.*,
            s.title,
            s.source,
            s.source_url,
            s.listing_url,
            s.detail_url,
            s.application_url,
            s.verified_live_url,
            s.url_status,
            s.url_http_status,
            s.url_last_checked_at,
            s.url_error,
            s.essay_prompt,
            s.deadline,
            s.amount
        FROM application_preparations ap
        JOIN scholarships s ON s.id = ap.scholarship_id
        WHERE ap.id = %s
        """,
        (preparation_id,),
    )
    return dict(row) if row else None


def fetch_submission_packet(scholarship_id: str) -> Dict[str, object] | None:
    preparation = fetch_one(
        """
        SELECT
            ap.id AS preparation_id,
            ap.essay_draft_id,
            s.title,
            s.essay_prompt
        FROM application_preparations ap
        JOIN scholarships s ON s.id = ap.scholarship_id
        WHERE ap.scholarship_id = %s
        ORDER BY ap.updated_at DESC
        LIMIT 1
        """,
        (scholarship_id,),
    )
    if not preparation:
        return None

    fields = [
        dict(row)
        for row in fetch_all(
            """
            SELECT field_name, value_text AS value, source_type, source_reference, confidence, needs_review, required
            FROM application_fields
            WHERE preparation_id = %s
            ORDER BY required DESC, field_name ASC
            """,
            (preparation["preparation_id"],),
        )
    ]
    draft = fetch_one(
        """
        SELECT content
        FROM drafts
        WHERE id = %s
        """,
        (preparation["essay_draft_id"],),
    ) if preparation.get("essay_draft_id") else None

    return {
        "preparation_id": str(preparation["preparation_id"]),
        "scholarship_title": str(preparation["title"]),
        "essay_prompt": preparation.get("essay_prompt"),
        "draft_content": draft["content"] if draft else "",
        "fields": fields,
    }


def list_blocked_preparations(limit: int = 25) -> List[Dict[str, object]]:
    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT id AS preparation_id, blocker_reason
            FROM application_preparations
            WHERE status = 'blocked_action_needed'
            ORDER BY updated_at DESC
            LIMIT %s
            """,
            (limit,),
        )
    ]


# ─── Audit & Monitoring ─────────────────────────────────────────────────────

def list_submission_audit_summary(limit: int = 100) -> List[Dict[str, object]]:
    """Return enriched submission records with scholarship title and source."""
    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT
                sub.id,
                sub.submitted_at,
                sub.submission_url,
                sub.status,
                sub.screenshot_path,
                sub.confirmation_url,
                sub.confirmation_reference,
                sub.error_message,
                s.title,
                s.source,
                s.amount,
                s.deadline
            FROM submissions sub
            JOIN scholarships s ON s.id = sub.scholarship_id
            ORDER BY sub.submitted_at DESC NULLS LAST
            LIMIT %s
            """,
            (limit,),
        )
    ]


def has_recent_submission(submission_url: str, days: int = 30) -> bool:
    """True if any submission to this URL exists within the past N days."""
    normalized = submission_url.rstrip("/").split("?")[0]
    row = fetch_one(
        """
        SELECT id FROM submissions
        WHERE (
            submission_url = %s
            OR submission_url LIKE %s
        )
        AND submitted_at >= NOW() - (%s || ' days')::INTERVAL
        LIMIT 1
        """,
        (normalized, normalized + "%", str(days)),
    )
    return row is not None


# ─── Review Flow ────────────────────────────────────────────────────────────

def get_pending_reviews(limit: int = 20) -> List[Dict[str, object]]:
    """List preparations pending human review, ordered by priority."""
    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT
                ap.id AS preparation_id,
                ap.status,
                ap.priority_score,
                ap.essay_status,
                ap.current_url,
                ap.review_summary,
                ap.screenshot_paths,
                ap.blocker_reason,
                ap.updated_at,
                ap.essay_draft_id,
                s.id AS scholarship_id,
                s.title,
                s.source,
                s.amount,
                s.deadline,
                s.essay_prompt
            FROM application_preparations ap
            JOIN scholarships s ON s.id = ap.scholarship_id
        WHERE ap.status IN (%s, %s)
        ORDER BY ap.priority_score DESC, ap.updated_at DESC
        LIMIT %s
        """,
        (PrepStatus.READY_FOR_REVIEW, PrepStatus.RESEARCH_READY, limit),
        )
    ]


def get_preparation_with_draft(preparation_id: str) -> Dict[str, object] | None:
    row = fetch_one(
        """
        SELECT
            ap.*,
            s.title,
            s.source,
            s.amount,
            s.deadline,
            s.essay_prompt,
            d.content AS draft_content
        FROM application_preparations ap
        JOIN scholarships s ON s.id = ap.scholarship_id
        LEFT JOIN drafts d ON d.id = ap.essay_draft_id
        WHERE ap.id = %s
        """,
        (preparation_id,),
    )
    return dict(row) if row else None


def mark_preparation_approved(preparation_id: str, comment: str | None = None) -> None:
    execute(
        """
        UPDATE application_preparations
        SET status = %s, updated_at = NOW()
        WHERE id = %s
        """,
        (PrepStatus.APPROVED_TO_SUBMIT, preparation_id),
    )
    execute(
        """
        INSERT INTO review_events (preparation_id, event_type, actor, comment)
        VALUES (%s, 'approved', 'user', %s)
        """,
        (preparation_id, comment),
    )
    log_system_event(
        "preparation_approved",
        f"Preparation {preparation_id} approved for submission",
        {"preparation_id": preparation_id, "comment": comment},
    )

    try:
        from discord_bot import send_simple_message, is_discord_configured
        if is_discord_configured():
            import asyncio
            asyncio.create_task(send_simple_message(
                f"Preparation approved: `{preparation_id}` for submission",
                channel="review",
            ))
    except Exception:
        pass


def mark_preparation_denied(preparation_id: str, comment: str | None = None) -> None:
    execute(
        """
        UPDATE application_preparations
        SET status = %s,
            blocker_reason = %s,
            updated_at = NOW()
        WHERE id = %s
        """,
        (PrepStatus.BLOCKED_ACTION_NEEDED, comment or "Denied by user review", preparation_id),
    )
    execute(
        """
        INSERT INTO review_events (preparation_id, event_type, actor, comment)
        VALUES (%s, 'denied', 'user', %s)
        """,
        (preparation_id, comment),
    )
    log_system_event(
        "preparation_denied",
        f"Preparation {preparation_id} denied",
        {"preparation_id": preparation_id, "comment": comment},
    )

    try:
        from discord_bot import send_simple_message, is_discord_configured
        if is_discord_configured():
            import asyncio
            asyncio.create_task(send_simple_message(
                f"Preparation denied: `{preparation_id}` — {comment or 'No reason provided'}",
                channel="review",
            ))
    except Exception:
        pass


# ─── Essay Rating ────────────────────────────────────────────────────────────

def log_essay_rating(
    scholarship_id: str,
    draft_id: str,
    rating: int,
    comment: str | None = None,
) -> None:
    log_system_event(
        "essay_rating",
        f"Essay rated {rating}/5",
        {
            "scholarship_id": scholarship_id,
            "draft_id": draft_id,
            "rating": rating,
            "comment": comment,
        },
    )


# ─── Source Success Rate ─────────────────────────────────────────────────────

def get_source_success_rates() -> Dict[str, float]:
    """Return fraction of confirmed submissions per source. Empty dict if no data."""
    rows = fetch_all(
        """
        SELECT
            s.source,
            COUNT(sub.id)::float AS total,
            COUNT(CASE WHEN sub.status IN ('confirmed','submitted') THEN 1 END)::float AS confirmed
        FROM submissions sub
        JOIN scholarships s ON s.id = sub.scholarship_id
        GROUP BY s.source
        """
    )
    return {
        str(row["source"]): float(row["confirmed"]) / max(float(row["total"]), 1.0)
        for row in rows
    }


# ─── Retry Tracking ─────────────────────────────────────────────────────────

def increment_preparation_retry(preparation_id: str) -> int:
    """Bump retry_count, set last_retry_at. Returns new count."""
    row = fetch_one(
        """
        UPDATE application_preparations
        SET retry_count = COALESCE(retry_count, 0) + 1,
            last_retry_at = NOW(),
            updated_at = NOW()
        WHERE id = %s
        RETURNING retry_count
        """,
        (preparation_id,),
    )
    return int(row["retry_count"]) if row else 0


def mark_scholarship_expired(scholarship_id: str, reason: str = "Scholarship appears closed") -> None:
    execute(
        """
        UPDATE scholarships
        SET status = %s, url_status = 'closed', updated_at = NOW()
        WHERE id = %s
        """,
        (PrepStatus.EXPIRED, scholarship_id),
    )
    execute(
        """
        UPDATE application_preparations
        SET status = %s,
            blocker_reason = %s,
            updated_at = NOW()
        WHERE scholarship_id = %s
        AND status NOT IN ('submitted', 'failed')
        """,
        (PrepStatus.BLOCKED_ACTION_NEEDED, reason, scholarship_id),
    )


def store_discovered_fields(preparation_id: str, fields: List[str]) -> None:
    execute(
        """
        UPDATE application_preparations
        SET discovered_fields = %s, updated_at = NOW()
        WHERE id = %s
        """,
        (json.dumps(fields), preparation_id),
    )


def record_submission_confirmation(
    submission_id: str,
    *,
    confirmation_url: str | None,
    confirmation_reference: str | None,
) -> None:
    execute(
        """
        UPDATE submissions
        SET confirmation_url = %s,
            confirmation_reference = %s,
            status = 'confirmed'
        WHERE id = %s
        """,
        (confirmation_url, confirmation_reference, submission_id),
    )


# ─── Approval Reconciliation ─────────────────────────────────────────────────

def reconcile_approved_deliveries() -> int:
    """Fix the approval-submission gap.

    Any application_preparation that has a notification with status='approved'
    but still has status='ready_for_review' is promoted to 'approved_to_submit'.
    Returns the number of rows updated.
    """
    row = fetch_one(
        """
        WITH updated AS (
            UPDATE application_preparations
        SET status = %s, updated_at = NOW()
        WHERE id IN (
        SELECT DISTINCT preparation_id
        FROM telegram_notifications
        WHERE status = 'approved'
        )
        AND status = %s
            RETURNING id
        )
        SELECT COUNT(*) AS count FROM updated
        """,
        (PrepStatus.APPROVED_TO_SUBMIT, PrepStatus.READY_FOR_REVIEW),
    )
    count = int(row["count"]) if row else 0
    if count > 0:
        log_system_event(
            "reconcile_approvals",
            f"Reconciled {count} approved preparation(s) to approved_to_submit",
            {"count": count},
        )
    return count


# ─── Recommender Tracking ─────────────────────────────────────────────────────

def upsert_recommender(
    scholarship_id: str,
    preparation_id: str | None = None,
    *,
    recommender_email: str | None = None,
    recommender_name: str | None = None,
    scholarship_title: str = "",
) -> str:
    """Insert or update a recommender row; generate a draft request email."""
    draft_email = _build_recommender_draft(scholarship_title, recommender_name)
    row = fetch_one(
        """
        INSERT INTO recommenders (
            scholarship_id, preparation_id, recommender_email,
            recommender_name, status, draft_email_text
        )
        VALUES (%s, %s, %s, %s, 'pending', %s)
        ON CONFLICT (scholarship_id) DO UPDATE SET
            preparation_id = COALESCE(EXCLUDED.preparation_id, recommenders.preparation_id),
            recommender_email = COALESCE(EXCLUDED.recommender_email, recommenders.recommender_email),
            recommender_name = COALESCE(EXCLUDED.recommender_name, recommenders.recommender_name),
            draft_email_text = EXCLUDED.draft_email_text,
            updated_at = NOW()
        RETURNING id
        """,
        (scholarship_id, preparation_id, recommender_email, recommender_name, draft_email),
    )
    return str(row["id"])


def _build_recommender_draft(scholarship_title: str, recommender_name: str | None) -> str:
    greeting = f"Dear {recommender_name}," if recommender_name else "Dear Professor / Mentor,"
    return (
        f"{greeting}\n\n"
        "I am applying for a scholarship and would be grateful if you could provide a letter of "
        f"recommendation on my behalf for: {scholarship_title or 'a scholarship I am pursuing'}.\n\n"
        "The letter should highlight my academic performance, character, and potential for "
        "success in my field of study. Please let me know if you need any additional information "
        "or materials to complete the recommendation.\n\n"
        "Thank you sincerely for your time and support.\n\n"
        "Best regards,"
    )


def list_recommenders(limit: int = 50) -> List[Dict[str, object]]:
    """Return all recommender rows ordered by creation date."""
    return [
        dict(row)
        for row in fetch_all(
            """
            SELECT r.*, s.title AS scholarship_title, s.deadline
            FROM recommenders r
            JOIN scholarships s ON s.id = r.scholarship_id
            ORDER BY r.created_at DESC
            LIMIT %s
            """,
            (limit,),
        )
    ]
