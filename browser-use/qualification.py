from __future__ import annotations

import math
from datetime import date
from typing import Dict, List, Optional
from urllib.parse import urlparse


AGGREGATOR_HOSTS = {
    "bold.org",
    "www.bold.org",
    "fastweb.com",
    "www.fastweb.com",
    "scholarships360.org",
    "www.scholarships360.org",
}


def _days_until(deadline: str | date | None) -> int | None:
    if not deadline:
        return None
    if isinstance(deadline, date):
        return (deadline - date.today()).days
    return (date.fromisoformat(deadline) - date.today()).days


def _text(*values: object) -> str:
    return " ".join(str(value or "") for value in values).lower()


def _host(url: object) -> str:
    if not url:
        return ""
    return urlparse(str(url)).netloc.lower()


def _education_text(facts: Dict[str, object]) -> str:
    return _text(
        facts.get("year"),
        facts.get("education"),
        facts.get("background_1"),
        facts.get("background_2"),
    )


def _fit_bonus(scholarship: Dict[str, object]) -> float:
    haystack = _text(
        scholarship.get("title"),
        scholarship.get("eligibility"),
        scholarship.get("description"),
        scholarship.get("source"),
    )
    if "computer science" in haystack or "stem" in haystack:
        return 25
    if "engineering" in haystack or "technology" in haystack:
        return 18
    return 10


def _trust_bonus(scholarship: Dict[str, object]) -> float:
    url_status = str(scholarship.get("url_status") or "")
    verified_host = _host(scholarship.get("verified_live_url"))
    candidate_host = (
        _host(scholarship.get("application_url"))
        or _host(scholarship.get("detail_url"))
        or _host(scholarship.get("listing_url"))
        or _host(scholarship.get("source_url"))
    )

    if url_status == "verified" and verified_host:
        return 22 if verified_host not in AGGREGATOR_HOSTS else 16

    if url_status == "research_needed":
        return 4 if candidate_host and candidate_host not in AGGREGATOR_HOSTS else 0

    if url_status == "candidate":
        return 6 if candidate_host and candidate_host not in AGGREGATOR_HOSTS else 3

    if url_status == "login_required":
        return -2 if candidate_host in AGGREGATOR_HOSTS or not candidate_host else 2

    if url_status in {"dead", "closed"}:
        return -10

    source = str(scholarship.get("source") or "")
    if source in {"ucsc_financial_aid", "ucsc", "foundation", "employer"}:
        return 10
    if source in {"bold_org", "scholarships360", "fastweb"}:
        return 2
    return 5


def _estimated_effort_minutes(scholarship: Dict[str, object]) -> float:
    minutes = 8.0
    url_status = str(scholarship.get("url_status") or "")

    if url_status == "verified":
        minutes -= 2
    elif url_status == "login_required":
        minutes += 14
    elif url_status == "research_needed":
        minutes += 8
    elif url_status == "candidate":
        minutes += 5
    elif url_status in {"dead", "closed"}:
        minutes += 30

    if scholarship.get("essay_prompt"):
        minutes += 16

    word_limit = scholarship.get("word_limit")
    if isinstance(word_limit, (int, float)):
        minutes += min(12, max(0.0, float(word_limit)) / 80.0)

    verified_host = _host(scholarship.get("verified_live_url"))
    if verified_host and verified_host not in AGGREGATOR_HOSTS:
        minutes -= 2

    return max(6.0, minutes)


def _deadline_urgency(days_until_deadline: int | None) -> float:
    """Exponential urgency that peaks near the deadline.

    0 days left → 40 pts  |  7 days → ~32  |  14 days → ~22  |  30 days → ~10
    >60 days → ~2 pts      |  no deadline → 5 pts (small nudge)
    """
    if days_until_deadline is None:
        return 5.0
    days = max(days_until_deadline, 0)
    # Decay half-life ≈ 21 days so close deadlines dominate
    return min(40.0, 40.0 * math.exp(-days / 21.0))


def _essay_efficiency_bonus(scholarship: Dict[str, object]) -> float:
    """Reward scholarships with high award but short/no essay.

    No essay = +20.  Essay with word_limit set: bonus = min(15, amount / word_limit * 10).
    """
    essay_prompt = scholarship.get("essay_prompt")
    if not essay_prompt:
        return 20.0  # quick win: no essay needed

    word_limit = scholarship.get("word_limit")
    amount = float(scholarship.get("amount") or 0)
    if word_limit is not None and float(word_limit) > 0:
        ratio = amount / float(word_limit)
        return min(15.0, ratio * 10.0)

    return 0.0


def _source_success_bonus(scholarship: Dict[str, object], success_rates: Dict[str, float] | None) -> float:
    """Add up to +10 for sources with high historical submission success; penalise poor ones."""
    if not success_rates:
        return 0.0
    source = str(scholarship.get("source") or "")
    rate = success_rates.get(source)
    if rate is None:
        return 0.0
    # rate 0.0–1.0 → bonus −5 to +10
    return round(-5.0 + rate * 15.0, 1)


def assign_tier(score: float) -> str:
    if score >= 80:
        return "high"
    elif score >= 50:
        return "medium"
    else:
        return "low"


def check_eligibility(scholarship: Dict[str, object], profile: Dict[str, object]) -> Dict[str, object]:
    reasons: List[str] = []
    warnings: List[str] = []

    gpa_required = scholarship.get("minimum_gpa")
    if gpa_required is not None and profile.get("gpa") is not None:
        try:
            if float(profile["gpa"]) < float(gpa_required):
                reasons.append(f"GPA {profile['gpa']} below minimum {gpa_required}")
        except (ValueError, TypeError):
            warnings.append(
                f"Could not compare GPA values: profile={profile.get('gpa')}, required={gpa_required}"
            )

    enrollment = scholarship.get("enrollment_status")
    if enrollment and profile.get("enrollment_status"):
        if str(enrollment).lower() != str(profile["enrollment_status"]).lower():
            reasons.append(
                f"Enrollment status mismatch: need {enrollment}, have {profile['enrollment_status']}"
            )

    citizenship = scholarship.get("citizenship_requirement")
    if citizenship and profile.get("citizenship_status"):
        allowed = [c.strip().lower() for c in str(citizenship).split(",")]
        if str(profile["citizenship_status"]).lower() not in allowed and "any" not in allowed:
            reasons.append(
                f"Citizenship requirement not met: need {citizenship}, have {profile['citizenship_status']}"
            )

    state = scholarship.get("state_residency")
    if state and profile.get("state"):
        allowed_states = [s.strip().lower() for s in str(state).split(",")]
        if str(profile["state"]).lower() not in allowed_states and "all" not in allowed_states:
            warnings.append(f"State residency: need {state}, have {profile['state']}")

    field_of_study = scholarship.get("field_of_study")
    if field_of_study and profile.get("major"):
        allowed_fields = [f.strip().lower() for f in str(field_of_study).split(",")]
        major_lower = str(profile["major"]).lower()
        if not any(f in major_lower or major_lower in f for f in allowed_fields) and "any" not in allowed_fields:
            warnings.append(f"Field of study: scholarship requires {field_of_study}, major is {profile['major']}")

    return {
        "eligible": len(reasons) == 0,
        "reasons": reasons,
        "warnings": warnings,
    }


def qualify_scholarship(
    scholarship: Dict[str, object],
    facts: Dict[str, object],
    source_success_rates: Dict[str, float] | None = None,
) -> Dict[str, object]:
    reasons: List[str] = []
    eligible = True
    needs_review = False

    eligibility_check = check_eligibility(scholarship, facts)
    reasons.extend(eligibility_check["reasons"])
    if not eligibility_check["eligible"]:
        eligible = False

    haystack = _text(
        scholarship.get("title"),
        scholarship.get("eligibility"),
        scholarship.get("description"),
    )
    major_text = str(facts.get("major", "")).lower()

    if "north carolina" in haystack and "north carolina" not in _text(facts.get("school"), facts.get("state")):
        eligible = False
        reasons.append("Geography mismatch: scholarship appears limited to North Carolina")

    if any(token in haystack for token in ("female", "women", "woman", "girls")) and "he/him" in _text(facts.get("pronouns"), facts.get("background_1")):
        eligible = False
        reasons.append("Gender mismatch: scholarship appears limited to women")

    if "computer science" in haystack and "computer science" not in major_text:
        eligible = False
        reasons.append("Field-of-study mismatch")

    if any(token in haystack for token in ("high school senior", "high school student", "high school juniors", "high school sophomores")) and "high school" not in _education_text(facts):
        eligible = False
        reasons.append("Education-level mismatch: scholarship appears limited to high school students")

    if "graduate student" in haystack and "undergraduate" not in haystack and "grad" not in _text(facts.get("year")):
        eligible = False
        reasons.append("Education-level mismatch: scholarship appears graduate-only")

    if scholarship.get("eligibility") in (None, ""):
        needs_review = True
        reasons.append("Eligibility text missing; requires review")

    days_until_deadline = _days_until(scholarship.get("deadline")) # type: ignore[arg-type]
    if days_until_deadline is not None and days_until_deadline < 0:
        eligible = False
        reasons.append("Deadline passed: scholarship appears expired")

    if not eligible:
        return {
            "eligible": False,
            "needs_review": needs_review,
            "reasons": reasons,
            "priority_score": 0.0,
            "tier": "ineligible",
            "days_until_deadline": days_until_deadline,
            "scoring_breakdown": {
                "amount_points": 0.0,
                "fit_bonus": 0.0,
                "urgency": 0.0,
                "trust_bonus": 0.0,
                "essay_efficiency": 0.0,
                "source_bonus": 0.0,
                "effort_minutes": 0.0,
            },
        }

    amount = float(scholarship.get("amount") or 0)
    fit_bonus = _fit_bonus(scholarship)
    trust_bonus = _trust_bonus(scholarship)
    urgency = _deadline_urgency(days_until_deadline)
    essay_efficiency = _essay_efficiency_bonus(scholarship)
    source_bonus = _source_success_bonus(scholarship, source_success_rates)
    amount_points = min(45.0, (amount / 1000.0) * 5.0)
    effort_minutes = _estimated_effort_minutes(scholarship)
    value_points = amount_points + fit_bonus + urgency + trust_bonus + essay_efficiency + source_bonus

    if effort_minutes == 0:
        priority_score = 0.0
    else:
        priority_score = max(0.0, min(100.0, (value_points * 10.0) / effort_minutes))

    tier = assign_tier(priority_score)

    return {
        "eligible": eligible,
        "needs_review": needs_review,
        "reasons": reasons,
        "priority_score": priority_score,
        "tier": tier,
        "days_until_deadline": days_until_deadline,
        "scoring_breakdown": {
            "amount_points": round(amount_points, 1),
            "fit_bonus": round(fit_bonus, 1),
            "urgency": round(urgency, 1),
            "trust_bonus": round(trust_bonus, 1),
            "essay_efficiency": round(essay_efficiency, 1),
            "source_bonus": round(source_bonus, 1),
            "effort_minutes": round(effort_minutes, 1),
        },
    }
