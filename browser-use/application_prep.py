from __future__ import annotations

from typing import Dict, Iterable, List


CANONICAL_FIELDS = [
    ("full_name", "full_name"),
    ("preferred_name", "preferred_name"),
    ("email", "email"),
    ("phone", "phone"),
    ("linkedin_url", "linkedin_url"),
    ("school", "school"),
    ("major", "major"),
    ("gpa", "gpa"),
    ("us_citizen", "us_citizen"),
]

DOCUMENT_FIELD_HINTS = {
    "resume",
    "resume_url",
    "cv",
    "transcript",
    "writing_sample",
    "portfolio",
    "cover_letter",
    "document",
    "upload",
}

RECOMMENDER_FIELD_HINTS = {
    "recommendation",
    "recommendation_letter",
    "recommendation_letter_1",
    "recommendation_letter_2",
    "reference",
    "recommender",
    "referee",
    "letter_of_rec",
}

IDENTITY_FIELD_HINTS = {
    "government_id",
    "photo_id",
    "driver_license",
    "drivers_license",
    "passport",
    "identity_verification",
    "id_verification",
    "ssn",
    "social_security",
}


def _normalize_field_name(field_name: str) -> str:
    return field_name.strip().lower().replace(" ", "_")


def _classify_missing_blocker(missing: Iterable[str]) -> str:
    normalized = {_normalize_field_name(field) for field in missing}
    if not normalized:
        return "missing_fields"
    if normalized & RECOMMENDER_FIELD_HINTS:
        return "recommender_required"
    if normalized & IDENTITY_FIELD_HINTS:
        return "identity_required"
    if normalized & DOCUMENT_FIELD_HINTS:
        return "missing_documents"
    return "missing_fields"


def build_canonical_fields(fact_map: Dict[str, object]) -> List[Dict[str, object]]:
    fields: List[Dict[str, object]] = []
    for field_name, source_key in CANONICAL_FIELDS:
        if source_key not in fact_map:
            continue
        fields.append(
            {
                "field_name": field_name,
                "value": fact_map[source_key],
                "source_type": "fact_ledger",
                "source_key": source_key,
                "confidence": 1.0,
            }
        )
    return fields


def summarize_preparation(
    *,
    required_fields: Iterable[str],
    available_fields: Dict[str, object],
    essay_ready: bool,
    screenshots: List[str],
    verified_live_url: str | None = None,
    url_status: str | None = None,
    overlap_blocked: bool = False,
    overlap_score: float | None = None,
    manual_review_required: bool = False,
) -> Dict[str, object]:
    missing = [field for field in required_fields if field not in available_fields]
    requires_individual_review = "essay" in required_fields
    if "essay" in required_fields and not essay_ready and "essay" not in missing:
        missing.append("essay")

    screenshot_pending = not bool(screenshots)
    readiness_score = max(0, 100 - len(missing) * 20 + (10 if screenshots else 0))
    blocker_category = None
    if missing or overlap_blocked:
        status = "blocked_action_needed"
        blocker_category = "essay_overlap" if overlap_blocked else _classify_missing_blocker(missing)
    elif url_status in {"dead", "closed", "login_required"}:
        status = "blocked_action_needed"
        blocker_category = {
            "login_required": "auth_required",
            "dead": "verification_failed",
            "closed": "verification_failed",
        }.get(url_status)
    elif manual_review_required:
        status = "blocked_action_needed"
        blocker_category = "manual_review"
    elif verified_live_url and url_status == "verified":
        status = "ready_for_review"
    else:
        status = "research_ready"
    approval_mode = None
    if status == "ready_for_review":
        approval_mode = "individual" if requires_individual_review else "batch"
    return {
        "status": status,
        "missing_requirements": missing,
        "ready_except_for": missing if missing and verified_live_url and url_status == "verified" else [],
        "readiness_score": readiness_score,
        "screenshot_pending": screenshot_pending,
        "verified_live_url": verified_live_url,
        "url_status": url_status,
        "overlap_blocked": overlap_blocked,
        "overlap_score": overlap_score,
        "approval_mode": approval_mode,
        "blocker_category": blocker_category,
    }
