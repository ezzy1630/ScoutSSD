from __future__ import annotations

import base64
import json
import logging
import mimetypes
import os
import re
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_REFERENCE_RE = re.compile(
    r"(?:reference|receipt|confirmation|submission|application)\s*(?:number|id|#|no\.?)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-]{5,})",
    re.IGNORECASE,
)


def _clean_text(value: str) -> str:
    text = value.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text.strip("`")
        text = text.rsplit("```", 1)[0]
    return text.strip()


def _extract_candidate_text(response: dict[str, Any]) -> str:
    candidates = response.get("candidates") or []
    for candidate in candidates:
        content = candidate.get("content") or {}
        parts = content.get("parts") or []
        for part in parts:
            text = part.get("text")
            if isinstance(text, str) and text.strip():
                return text.strip()
    return ""


def _extract_reference_from_text(text: str) -> str | None:
    match = _REFERENCE_RE.search(text)
    if match:
        return match.group(1).strip()
    match = re.search(r"\b([A-Z0-9]{6,}(?:-[A-Z0-9]{4,})+)\b", text)
    if match:
        return match.group(1).strip()
    match = re.search(r"\b([A-Z0-9]{8,})\b", text)
    if match:
        return match.group(1).strip()
    return None


def extract_confirmation_receipt(
    screenshot_path: str,
    *,
    scholarship_title: str | None = None,
    source_name: str | None = None,
    model_name: str | None = None,
) -> dict[str, object]:
    path = Path(screenshot_path)
    if not path.exists():
        return {"ok": False, "reason": "missing_screenshot"}

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {"ok": False, "reason": "missing_gemini_api_key"}

    mime_type = mimetypes.guess_type(path.name)[0] or "image/png"
    raw = path.read_bytes()
    encoded = base64.b64encode(raw).decode("ascii")
    model = (model_name or os.getenv("GEMINI_FLASH_MODEL") or "gemini-2.5-flash").strip()
    prompt = (
        "You are reading a scholarship submission confirmation screenshot.\n"
        "Extract the confirmation or receipt number if one is visible.\n"
        "Return strict JSON with keys: receipt_number, confidence, evidence, extracted_text.\n"
        "Use null for receipt_number if none is visible.\n"
    )
    if scholarship_title:
        prompt += f"Scholarship title: {scholarship_title}\n"
    if source_name:
        prompt += f"Source: {source_name}\n"

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": encoded,
                        }
                    },
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
        },
    }

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.warning("Gemini receipt OCR failed for %s: %s", path, exc)
        return {"ok": False, "reason": str(exc)}

    text = _clean_text(_extract_candidate_text(data))
    parsed: dict[str, object] = {}
    if text:
        try:
            parsed = json.loads(text)
        except Exception:
            parsed = {"extracted_text": text}

    receipt_number = parsed.get("receipt_number") if isinstance(parsed, dict) else None
    if not receipt_number and text:
        receipt_number = _extract_reference_from_text(text)

    return {
        "ok": True,
        "receipt_number": receipt_number,
        "confidence": parsed.get("confidence") if isinstance(parsed, dict) else None,
        "evidence": parsed.get("evidence") if isinstance(parsed, dict) else None,
        "extracted_text": parsed.get("extracted_text") if isinstance(parsed, dict) else text,
        "model": model,
        "mime_type": mime_type,
    }
