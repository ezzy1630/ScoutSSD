from __future__ import annotations

from typing import Dict, Iterable, List

from statuses import PrepStatus


CANONICAL_FIELDS = [
    "full_name",
    "email",
    "phone",
    "date_of_birth",
    "address",
    "city",
    "state",
    "zip_code",
    "country",
    "high_school",
    "high_school_gpa",
    "high_school_graduation_year",
    "university",
    "university_gpa",
    "major",
    "minor",
    "expected_graduation",
    "extracurricular_activities",
    "honors_and_awards",
    "community_service",
    "work_experience",
    "financial_need_description",
    "career_goals",
    "personal_statement_prompt",
    "personal_statement_response",
    "recommendation_letter_1_name",
    "recommendation_letter_1_email",
    "recommendation_letter_2_name",
    "recommendation_letter_2_email",
    "additional_essay_1_prompt",
    "additional_essay_1_response",
    "fafsa_sar_received",
    "expected_family_contribution",
    "citizenship_status",
    "first_generation_college_student",
    "disability_status",
    "military_status",
    "veteran_status",
    "gender",
    "race_ethnicity",
    "religion",
    "organization_affiliations",
    "employer",
    "linkedin_url",
    "portfolio_url",
]

_LEGACY_FIELD_MAP = {
    "preferred_name": None,
    "school": "university",
    "gpa": "university_gpa",
    "us_citizen": "citizenship_status",
}

_CANONICAL_TO_LEGACY: Dict[str, str] = {}
for _old, _new in _LEGACY_FIELD_MAP.items():
    if _new is not None:
        _CANONICAL_TO_LEGACY[_new] = _old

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
    for field_name in CANONICAL_FIELDS:
        source_key = field_name
        if source_key not in fact_map:
            legacy = _CANONICAL_TO_LEGACY.get(source_key)
            if legacy and legacy in fact_map:
                source_key = legacy
            else:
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


def calculate_readiness_score(
    filled_fields: Dict[str, object] | List[str],
    *,
    total_required: int | None = None,
    missing_count: int = 0,
    has_screenshots: bool = False,
) -> int:
    if isinstance(filled_fields, dict):
        filled = {k for k, v in filled_fields.items() if v is not None and v != ""}
    else:
        filled = set(filled_fields)
    if total_required is not None:
        missing_count = max(0, total_required - len(filled))
    score = 100 - missing_count * 20 + (10 if has_screenshots else 0)
    return max(0, min(score, 100))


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
    readiness_score = max(0, min(100 - len(missing) * 20 + (10 if screenshots else 0), 100))
    blocker_category = None
    if missing or overlap_blocked:
        status = PrepStatus.BLOCKED_ACTION_NEEDED
        blocker_category = "essay_overlap" if overlap_blocked else _classify_missing_blocker(missing)
    elif url_status in {"dead", "closed", "login_required"}:
        status = PrepStatus.BLOCKED_ACTION_NEEDED
        blocker_category = {
            "login_required": "auth_required",
            "dead": "verification_failed",
            "closed": "verification_failed",
        }.get(url_status)
    elif manual_review_required:
        status = PrepStatus.BLOCKED_ACTION_NEEDED
        blocker_category = "manual_review"
    elif verified_live_url and url_status == "verified":
        status = PrepStatus.READY_FOR_REVIEW
    else:
        status = PrepStatus.RESEARCH_READY
    approval_mode = None
    if status == PrepStatus.READY_FOR_REVIEW:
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


_PERSONAL_FIELDS = [
    "full_name", "email", "phone", "date_of_birth", "address", "city",
    "state", "zip_code", "country", "gender", "race_ethnicity",
    "citizenship_status", "military_status", "veteran_status",
    "disability_status", "religion", "linkedin_url", "portfolio_url",
]

_ACADEMIC_FIELDS = [
    "high_school", "high_school_gpa", "high_school_graduation_year",
    "university", "university_gpa", "major", "minor", "expected_graduation",
    "extracurricular_activities", "honors_and_awards",
    "first_generation_college_student",
]

_FINANCIAL_FIELDS = [
    "financial_need_description", "fafsa_sar_received",
    "expected_family_contribution", "employer",
]


def build_document_pack(preparation_id: str) -> dict:
    from db import get_conn

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM application_preparations WHERE id = %s",
                (preparation_id,),
            )
            row = cur.fetchone()
            if not row:
                raise ValueError(f"Preparation {preparation_id} not found")
            cols = [desc[0] for desc in cur.description]
            prep = dict(zip(cols, row))

    personal_info = {f: prep.get(f) for f in _PERSONAL_FIELDS if prep.get(f) is not None}
    academic_info = {f: prep.get(f) for f in _ACADEMIC_FIELDS if prep.get(f) is not None}
    financial_info = {f: prep.get(f) for f in _FINANCIAL_FIELDS if prep.get(f) is not None}

    essays = []
    if prep.get("personal_statement_prompt") and prep.get("personal_statement_response"):
        essays.append({"prompt": prep["personal_statement_prompt"], "response": prep["personal_statement_response"]})
    for i in range(1, 4):
        p_key = f"additional_essay_{i}_prompt"
        r_key = f"additional_essay_{i}_response"
        if prep.get(p_key) and prep.get(r_key):
            essays.append({"prompt": prep[p_key], "response": prep[r_key]})

    recommendations = []
    for i in range(1, 4):
        n_key = f"recommendation_letter_{i}_name"
        e_key = f"recommendation_letter_{i}_email"
        if prep.get(n_key):
            recommendations.append({"name": prep[n_key], "email": prep.get(e_key)})

    return {
        "personal_info": personal_info,
        "academic_info": academic_info,
        "essays": essays,
        "recommendations": recommendations,
        "financial_info": financial_info,
        "metadata": {
            "preparation_id": preparation_id,
            "scholarship_title": prep.get("scholarship_title"),
            "application_url": prep.get("application_url"),
            "priority_score": prep.get("priority_score"),
        },
    }


def save_preparation_field(preparation_id: str, field_name: str, value) -> None:
    if field_name not in CANONICAL_FIELDS:
        raise ValueError(f"Unknown field: {field_name}")
    from psycopg2 import sql
    from db import get_conn

    with get_conn() as conn:
        with conn.cursor() as cur:
            stmt = sql.SQL("UPDATE application_preparations SET {} = %s, updated_at = NOW() WHERE id = %s").format(
                sql.Identifier(field_name)
            )
            cur.execute(stmt, (value, preparation_id))
