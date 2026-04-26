"""field_discovery.py — Dynamic form field detection (item 4).

Visits a scholarship application URL with Playwright, extracts all visible
input/select/textarea elements, and maps them to canonical field names.
This runs *before* essay generation so that the preparation only includes
fields the form actually asks for (no more phantom LinkedIn suggestions).
"""
from __future__ import annotations

import re
from typing import Dict, List

# ─── Canonical field → search tokens ────────────────────────────────────────
# Ordered from most-specific to least-specific so the first match wins.
CANONICAL_FIELD_MAP: List[tuple[str, List[str]]] = [
    ("full_name",     ["full name", "fullname", "your name", "applicant name", "legal name"]),
    ("first_name",    ["first name", "firstname", "given name"]),
    ("last_name",     ["last name", "lastname", "surname", "family name"]),
    ("email",         ["email", "e-mail", "email address"]),
    ("phone",         ["phone", "telephone", "mobile", "cell", "contact number"]),
    ("linkedin_url",  ["linkedin", "linkedin url", "linkedin profile", "linkedin.com"]),
    ("school",        ["school", "college", "university", "institution", "enrolled at"]),
    ("major",         ["major", "field of study", "area of study", "program", "concentration", "degree program"]),
    ("gpa",           ["gpa", "grade point average", "grades", "cumulative gpa"]),
    ("graduation_year", ["graduation year", "grad year", "expected graduation", "class of", "year of graduation"]),
    ("us_citizen",    ["us citizen", "u.s. citizen", "citizenship", "eligible to work in the us"]),
    ("state",         ["state", "state of residence", "home state"]),
    ("zip_code",      ["zip", "zip code", "postal code"]),
    ("address",       ["address", "street address", "mailing address"]),
    ("dob",           ["date of birth", "dob", "birth date", "birthday"]),
    ("essay",         ["essay", "personal statement", "tell us about", "describe", "why do you deserve", "in 500 words", "in 250 words", "short answer", "response"]),
    ("resume",        ["resume", "cv", "curriculum vitae", "upload resume"]),
    ("transcript",    ["transcript", "unofficial transcript", "academic record"]),
    ("recommendation", ["recommendation", "letter of recommendation", "reference letter", "recommender"]),
    ("portfolio",     ["portfolio", "writing sample", "work sample"]),
    ("financial_need", ["financial need", "expected family contribution", "efc", "income", "household income", "fafsa"]),
    ("extracurriculars", ["extracurricular", "activities", "clubs", "organizations", "involvement"]),
    ("honors",        ["honors", "awards", "achievements"]),
]

_SKIP_INPUT_TYPES = {"hidden", "submit", "button", "image", "reset", "checkbox", "radio"}


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


def _match_canonical(label_text: str) -> str | None:
    normalized = _normalize(label_text)
    for canonical, tokens in CANONICAL_FIELD_MAP:
        if any(token in normalized for token in tokens):
            return canonical
    return None


async def discover_form_fields(
    url: str,
    source_name: str = "",
    session_state: Dict | None = None,
) -> List[str]:
    """Return a deduplicated list of canonical field names found on the page.

    Uses a headless Playwright browser. If a saved session_state is provided
    (e.g., for bold.org) it will be used so auth-gated pages load correctly.
    Falls back to an empty list on any error so the caller always gets a result.
    """
    try:
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = (
                await browser.new_context(storage_state=session_state)
                if session_state
                else await browser.new_context()
            )
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=25_000)
                await page.wait_for_timeout(1_500)
            except Exception:
                await context.close()
                await browser.close()
                return []

            fields: List[str] = []
            seen: set[str] = set()

            # Collect all form controls
            handles = await page.query_selector_all("input, select, textarea")
            for handle in handles:
                try:
                    tag = (await handle.evaluate("el => el.tagName.toLowerCase()") or "")
                    input_type = (await handle.get_attribute("type") or "").lower()
                    if input_type in _SKIP_INPUT_TYPES:
                        continue

                    # Build a bag of label clues
                    clues: List[str] = []

                    # 1. name / id attributes
                    for attr in ("name", "id", "placeholder"):
                        val = await handle.get_attribute(attr)
                        if val:
                            clues.append(val.replace("_", " ").replace("-", " "))

                    # 2. aria-label
                    aria = await handle.get_attribute("aria-label")
                    if aria:
                        clues.append(aria)

                    # 3. Associated <label> via id
                    elem_id = await handle.get_attribute("id")
                    if elem_id:
                        label_el = await page.query_selector(f"label[for='{elem_id}']")
                        if label_el:
                            label_text = await label_el.inner_text()
                            if label_text:
                                clues.append(label_text)

                    # 4. Closest ancestor label text (for implicit label wrapping)
                    try:
                        ancestor_label = await handle.evaluate(
                            """el => {
                                const lbl = el.closest('label');
                                return lbl ? lbl.innerText : '';
                            }"""
                        )
                        if ancestor_label:
                            clues.append(ancestor_label)
                    except Exception:
                        pass

                    for clue in clues:
                        canonical = _match_canonical(clue)
                        if canonical and canonical not in seen:
                            seen.add(canonical)
                            fields.append(canonical)
                            break  # first match wins for this element

                except Exception:
                    continue

            await context.close()
            await browser.close()
            return fields

    except Exception:
        return []


def filter_fields_to_discovered(
    canonical_fields: List[Dict],
    discovered: List[str],
) -> List[Dict]:
    """Keep only canonical fields whose field_name appears in discovered.

    If discovery returned an empty list (failed or timed out) we fall back
    to returning all canonical fields so nothing breaks.
    """
    if not discovered:
        return canonical_fields
    discovered_set = set(discovered)
    return [f for f in canonical_fields if f["field_name"] in discovered_set]
