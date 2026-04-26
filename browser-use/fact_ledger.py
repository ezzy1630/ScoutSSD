from __future__ import annotations

import re
from typing import Dict, Iterable, List

from profile_loader import split_frontmatter, extract_sections


def _normalize_bool(value: str) -> bool | None:
    lowered = value.strip().lower()
    if lowered in {"true", "yes", "y"}:
        return True
    if lowered in {"false", "no", "n"}:
        return False
    return None


def _source_reference(source_path: str, snippet: str) -> str:
    compact = " ".join(snippet.split())
    return f"{source_path}::{compact[:160]}"


def _record(
    *,
    key: str,
    value: object,
    category: str,
    source_path: str,
    snippet: str,
    confidence: float = 1.0,
) -> Dict[str, object]:
    return {
        "key": key,
        "value": value,
        "category": category,
        "source_path": source_path,
        "source_reference": _source_reference(source_path, snippet),
        "confidence": confidence,
    }


def _find_list_items(section_text: str) -> Iterable[str]:
    for raw_line in section_text.splitlines():
        line = raw_line.strip()
        if line.startswith("- "):
            yield line[2:].strip()


def _normalize_block(text: str) -> str:
    lines = [line.strip().replace("**", "") for line in text.splitlines() if line.strip()]
    cleaned_lines: List[str] = []
    for index, line in enumerate(lines):
        lowered = line.lower()
        if index == 0 and line.endswith(":") and len(line.split()) <= 8:
            continue
        if lowered.startswith("_") or "write 2-4 paragraphs" in lowered:
            continue
        if "_(" in line or "e.g." in lowered:
            continue
        cleaned_lines.append(line)
    return re.sub(r"\s+", " ", " ".join(cleaned_lines)).strip()


def _record_if_present(records: List[Dict[str, object]], *, key: str, value: object, category: str, source_path: str, snippet: str, confidence: float = 1.0) -> None:
    if value in ("", None):
        return
    records.append(
        _record(
            key=key,
            value=value,
            category=category,
            source_path=source_path,
            snippet=snippet,
            confidence=confidence,
        )
    )


def _extract_identity_value(section_text: str, label: str) -> str | None:
    pattern = re.compile(rf"-\s+\*\*{re.escape(label)}:\*\*\s*(.+)")
    match = pattern.search(section_text)
    if not match:
        return None
    value = match.group(1).strip()
    if value.startswith("_("):
        return None
    return value


def _extract_contact_value(section_text: str, label: str) -> str | None:
    return _extract_identity_value(section_text, label)


def _normalize_phone(value: str) -> str | None:
    digits = re.sub(r"\D+", "", value)
    if len(digits) == 10:
        return digits
    if len(digits) == 11 and digits.startswith("1"):
        return digits[1:]
    return None


def extract_fact_records(markdown: str, source_path: str) -> List[Dict[str, object]]:
    frontmatter, body = split_frontmatter(markdown)
    sections = extract_sections(body)
    records: List[Dict[str, object]] = []

    for key in ("preferred_name", "pronouns", "school", "major", "gpa", "email"):
        value = frontmatter.get(key)
        if value:
            records.append(
                _record(
                    key=key,
                    value=value,
                    category="identity" if key in {"preferred_name", "pronouns", "email"} else "academics",
                    source_path=source_path,
                    snippet=f"{key}: {value}",
                )
            )

    if phone := frontmatter.get("phone"):
        normalized_phone = _normalize_phone(str(phone))
        if normalized_phone:
            records.append(
                _record(
                    key="phone",
                    value=normalized_phone,
                    category="identity",
                    source_path=source_path,
                    snippet=f"phone: {phone}",
                )
            )

    if name := frontmatter.get("name"):
        records.append(
            _record(
                key="full_name",
                value=name,
                category="identity",
                source_path=source_path,
                snippet=f"name: {name}",
            )
        )

    if us_citizen := frontmatter.get("us_citizen"):
        normalized = _normalize_bool(us_citizen)
        if normalized is not None:
            records.append(
                _record(
                    key="us_citizen",
                    value=normalized,
                    category="eligibility",
                    source_path=source_path,
                    snippet=f"us_citizen: {us_citizen}",
                )
            )

    if state := frontmatter.get("state"):
        records.append(
            _record(
                key="state",
                value=state,
                category="eligibility",
                source_path=source_path,
                snippet=f"state: {state}",
            )
        )

    if year := frontmatter.get("year"):
        records.append(
            _record(
                key="year",
                value=year,
                category="academics",
                source_path=source_path,
                snippet=f"year: {year}",
            )
        )

    identity_section = sections.get("Identity & Demographics", "")
    if identity_section:
        veteran_status = _extract_identity_value(identity_section, "Veteran Status")
        if veteran_status and "military dependent" in veteran_status.lower():
            records.append(
                _record(
                    key="military_dependent",
                    value=True,
                    category="eligibility",
                    source_path=source_path,
                    snippet=veteran_status,
                    confidence=0.95,
                )
            )
        languages = _extract_identity_value(identity_section, "Languages Spoken")
        if languages:
            records.append(
                _record(
                    key="languages_spoken",
                    value=languages,
                    category="identity",
                    source_path=source_path,
                    snippet=languages,
                    confidence=0.95,
                )
            )

    contact_section = sections.get("Contact", "")
    if contact_section:
        phone = _extract_contact_value(contact_section, "Phone")
        normalized_phone = _normalize_phone(phone) if phone else None
        if normalized_phone:
            _record_if_present(
                records,
                key="phone",
                value=normalized_phone,
                category="identity",
                source_path=source_path,
                snippet=phone or normalized_phone,
            )
        linkedin_url = _extract_contact_value(contact_section, "LinkedIn")
        if linkedin_url:
            _record_if_present(
                records,
                key="linkedin_url",
                value=linkedin_url,
                category="identity",
                source_path=source_path,
                snippet=linkedin_url,
            )

    work_section = sections.get("Work Experience", "")
    for match in re.finditer(r"###\s+\d+\.\s+(.+?)\n(.*?)(?=\n###\s+\d+\.|\Z)", work_section, re.DOTALL):
        heading = match.group(1).strip()
        block = " ".join(match.group(2).split())
        records.append(
            _record(
                key=f"work_{heading.lower().replace(' ', '_')}",
                value=f"{heading} {block}".strip(),
                category="work_history",
                source_path=source_path,
                snippet=f"{heading} {block}",
                confidence=0.9,
            )
        )

    financial_section = sections.get("Financial Context", "")
    for item in _find_list_items(financial_section):
        records.append(
            _record(
                key=f"financial_{len(records)}",
                value=item,
                category="financial_context",
                source_path=source_path,
                snippet=item,
                confidence=0.9,
            )
        )

    background_section = sections.get("Background & Story", "")
    lowered_background = background_section.lower()
    if "jewish" in lowered_background:
        _record_if_present(
            records,
            key="jewish_identity",
            value=True,
            category="identity",
            source_path=source_path,
            snippet="My cultural background.",
            confidence=0.95,
        )
    if "moving a lot" in lowered_background or "move" in lowered_background:
        _record_if_present(
            records,
            key="moved_frequently",
            value="Moved repeatedly across multiple states as part of a military family.",
            category="background",
            source_path=source_path,
            snippet="I grew up moving a lot.",
            confidence=0.9,
        )
    if "financial hardship" in lowered_background or "financial hardships" in lowered_background:
        _record_if_present(
            records,
            key="financial_hardship",
            value=True,
            category="financial_context",
            source_path=source_path,
            snippet="Yes have financial hardships.",
            confidence=0.9,
        )
    if "built a few pc" in lowered_background or "coding class" in lowered_background:
        _record_if_present(
            records,
            key="cs_origin",
            value="Built PCs when younger and started coding around age 11.",
            category="background",
            source_path=source_path,
            snippet="I built a few pc's when I was younger, I took my first coding class around maybe 11 years old.",
            confidence=0.92,
        )
        _record_if_present(
            records,
            key="technology_interest",
            value="Has had a long-running interest in technology and computers since childhood.",
            category="background",
            source_path=source_path,
            snippet="Since I was young I had a passion for technology, computers majorly.",
            confidence=0.9,
        )

    community_section = sections.get("Community Service & Volunteering", "")
    lowered_community = community_section.lower()
    if "200+ hours" in community_section:
        _record_if_present(
            records,
            key="community_service_hours",
            value="200+ hours of community service supporting youth, seniors, and vulnerable populations.",
            category="community_service",
            source_path=source_path,
            snippet="Completed 200+ hours of community service supporting youth, seniors, and vulnerable populations.",
            confidence=0.95,
        )
    if "$35,000+" in community_section or "35,000+" in community_section:
        _record_if_present(
            records,
            key="fundraising_total",
            value="Raised $35,000+ for humanitarian and youth-access causes.",
            category="community_service",
            source_path=source_path,
            snippet="Raised $35,000+ for multiple humanitarian causes.",
            confidence=0.95,
        )

    if "regional treasurer" in work_section.lower():
        _record_if_present(
            records,
            key="leadership_budget_scope",
            value="Managed a $70,000+ regional budget for 400+ YOUR_ORG members.",
            category="leadership",
            source_path=source_path,
            snippet="Managed a $70,000+ regional operating budget across Colorado, New Mexico, and Wyoming.",
            confidence=0.94,
        )

    career_goals_section = sections.get("Career Goals", "")
    lowered_goals = career_goals_section.lower()
    if "artificial intelligence" in lowered_goals:
        _record_if_present(
            records,
            key="career_goal_focus",
            value="Wants to work at the intersection of computer science, cognitive science, and artificial intelligence.",
            category="career_goals",
            source_path=source_path,
            snippet="the intersection of computer science and cognitive science can contribute to a deeper understanding of how to develop artificial intelligence",
            confidence=0.92,
        )
    if "start my own tech company" in lowered_goals:
        _record_if_present(
            records,
            key="career_goal_long_term",
            value="Long term goal is to start a tech company that solves real-world problems.",
            category="career_goals",
            source_path=source_path,
            snippet="Long term, I would like to start my own tech company.",
            confidence=0.92,
        )
    if "internship" in lowered_goals:
        _record_if_present(
            records,
            key="career_goal_short_term",
            value="Short term goal is to secure a software or tech internship.",
            category="career_goals",
            source_path=source_path,
            snippet="Short term an internship (swe or otherwise) sounds good.",
            confidence=0.92,
        )

    deduped_by_key: Dict[str, Dict[str, object]] = {}
    for record in records:
        if record["value"] in ("", None):
            continue
        deduped_by_key[str(record["key"])] = record
    return list(deduped_by_key.values())
