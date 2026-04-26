"""vision_eligibility.py — Gemini Vision for scholarship eligibility extraction.

For scholarships with unclear eligibility (needs_review=True), passes a
screenshot to Gemini Vision to extract structured requirements:
  - Minimum GPA
  - Required majors / fields of study
  - Citizenship requirements
  - Academic year requirements (freshman / sophomore / junior / senior / graduate)

Gated by env var: SCOUTSCHOLAR_GEMINI_VISION_ENABLED=true
Requires: GOOGLE_API_KEY  (GEMINI_API_KEY still supported as a legacy alias)

Install: pip install google-generativeai
"""
from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path
from typing import Dict

from model_router import env_truthy

logger = logging.getLogger("vision_eligibility")

_EXTRACTION_PROMPT = """\
You are analyzing a scholarship webpage screenshot. Extract the following eligibility \
requirements and return ONLY a valid JSON object with these keys (use null if unknown):

{
  "gpa_min": <float or null>,
  "majors_required": <list of strings or null>,
  "citizenship_required": <list of strings or null>,
  "year_required": <list of strings: "freshman","sophomore","junior","senior","graduate" or null>,
  "notes": <string with any other important restriction, or null>
}

Return ONLY the JSON. No explanation, no markdown.
"""


def gemini_vision_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_GEMINI_VISION_ENABLED", default=False)


def _gemini_api_key() -> str | None:
    return os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")


def extract_eligibility_from_screenshot(screenshot_path: str) -> Dict[str, object]:
    """Call Gemini Vision to extract eligibility requirements from a scholarship screenshot.

    Returns a dict with keys: gpa_min, majors_required, citizenship_required,
    year_required, notes. Returns empty dict on error or when disabled.
    """
    if not gemini_vision_enabled():
        logger.debug("Gemini Vision disabled (SCOUTSCHOLAR_GEMINI_VISION_ENABLED not set)")
        return {}

    api_key = _gemini_api_key()
    if not api_key:
        logger.warning("GEMINI_API_KEY not set — cannot run vision eligibility extraction")
        return {}

    path = Path(screenshot_path)
    if not path.exists():
        logger.warning("Screenshot not found: %s", screenshot_path)
        return {}

    try:
        import google.generativeai as genai  # type: ignore

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")

        image_data = base64.b64encode(path.read_bytes()).decode("utf-8")
        suffix = path.suffix.lower().lstrip(".")
        mime_map = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}
        mime_type = mime_map.get(suffix, "image/png")

        response = model.generate_content(
            [
                _EXTRACTION_PROMPT,
                {"mime_type": mime_type, "data": image_data},
            ]
        )

        raw = response.text.strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.rsplit("```", 1)[0].strip()

        result = json.loads(raw)
        logger.info("Vision eligibility extracted from %s: %s", path.name, result)
        return result

    except ImportError:
        logger.error("google-generativeai not installed. Run: pip install google-generativeai")
        return {}
    except json.JSONDecodeError as exc:
        logger.warning("Vision response was not valid JSON: %s", exc)
        return {}
    except Exception as exc:
        logger.error("Vision eligibility extraction failed: %s", exc)
        return {}


def merge_vision_eligibility(
    existing_eligibility: str | None,
    vision_result: Dict[str, object],
) -> str | None:
    """Merge Gemini Vision extraction results into the eligibility text field.

    Appends a structured summary to any existing eligibility text so the
    qualify_scholarship() function has more signal to work with.
    """
    if not vision_result:
        return existing_eligibility

    parts: list[str] = []
    if existing_eligibility:
        parts.append(existing_eligibility.strip())

    gpa = vision_result.get("gpa_min")
    if gpa is not None:
        parts.append(f"Minimum GPA: {gpa}")

    majors = vision_result.get("majors_required")
    if majors and isinstance(majors, list):
        parts.append(f"Required majors: {', '.join(majors)}")

    citizenship = vision_result.get("citizenship_required")
    if citizenship and isinstance(citizenship, list):
        parts.append(f"Citizenship: {', '.join(citizenship)}")

    year = vision_result.get("year_required")
    if year and isinstance(year, list):
        parts.append(f"Academic year: {', '.join(year)}")

    notes = vision_result.get("notes")
    if notes:
        parts.append(str(notes))

    return " | ".join(parts) if parts else existing_eligibility
