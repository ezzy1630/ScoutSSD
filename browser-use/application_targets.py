from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse


_CLOSED_MARKERS = (
    "application closed",
    "scholarship closed",
    "deadline has passed",
    "applications are closed",
)

_AUTH_URL_MARKERS = (
    "/login",
    "/log-in",
    "/sign-in",
    "/signin",
    "/auth",
    "/session",
)

_LOGIN_GATE_MARKERS = (
    "log in to continue",
    "sign in to continue",
    "login to continue",
    "create an account to apply",
    "join to apply",
    "continue your application",
)

_CONFIRMATION_MARKERS = (
    "application submitted",
    "your application has been submitted",
    "submission received",
    "application received",
    "thanks for applying",
    "thank you for applying",
    "you are all set",
    "you're all set",
)

_REVIEW_MARKERS = (
    "review your application",
    "final review",
    "review and submit",
)


def _normalize(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def _looks_like_listing_page(lowered_url: str, lowered_html: str, source_name: str) -> bool:
    scholarship_link_count = len(re.findall(r"href=[\"'][^\"']*scholarship", lowered_html))

    if source_name == "fastweb":
        return "/directory/" in lowered_url or scholarship_link_count >= 3

    if source_name == "scholarships360":
        return scholarship_link_count >= 3 or "browse our scholarship list" in lowered_html

    if source_name == "bold_org":
        path = urlparse(lowered_url).path.rstrip("/")
        slug = path.split("/")[-1] if path else ""
        if path.startswith("/scholarships/by-"):
            return True
        if path.startswith("/scholarships/") and slug.endswith("scholarships") and not slug.endswith("scholarship"):
            return True
        if path.startswith("/scholarships/") and path not in {"", "/scholarships"}:
            return False
        return "apply for " in lowered_html and " scholarships" in lowered_html

    return (
        "/directory/" in lowered_url
        or "browse scholarships" in lowered_html
        or scholarship_link_count >= 4
    )


def _looks_like_login_page(lowered_url: str, lowered_html: str) -> bool:
    if "app.scholarships360.org/dashboard/scholarships/" in lowered_url:
        if _looks_like_confirmation_page(lowered_url, lowered_html, "scholarships360"):
            return False
        if _looks_like_review_step(lowered_url, lowered_html, "scholarships360"):
            return False
        return True

    has_password_input = bool(re.search(r"<input[^>]+type=[\"']password[\"']", lowered_html))
    has_auth_form = bool(
        re.search(r"<form[^>]+action=[\"'][^\"']*(login|log-?in|sign-?in|signin|auth|session)", lowered_html)
    )
    has_auth_heading = bool(
        re.search(r"<(?:title|h1|h2)[^>]*>[^<]{0,120}(sign in|log in|login|continue your application)", lowered_html)
    )
    has_auth_button = bool(
        re.search(r"<(?:button|input)[^>]*(sign in|log in|login|continue)", lowered_html)
    )
    has_continue_prompt = any(marker in lowered_html for marker in _LOGIN_GATE_MARKERS)
    looks_like_auth_url = any(marker in lowered_url for marker in _AUTH_URL_MARKERS)

    if has_password_input:
        return True

    if has_auth_form and (has_auth_button or has_auth_heading or has_continue_prompt):
        return True

    if has_auth_heading and (has_auth_button or has_continue_prompt or looks_like_auth_url):
        return True

    if has_continue_prompt and (has_auth_button or looks_like_auth_url):
        return True

    return False


def _looks_like_confirmation_page(lowered_url: str, lowered_html: str, source_name: str) -> bool:
    if "submit application" in lowered_html and "application submitted" not in lowered_html:
        return False

    if any(marker in lowered_html for marker in _CONFIRMATION_MARKERS):
        return True

    if source_name == "scholarships360" and "app.scholarships360.org/dashboard/scholarships/" in lowered_url:
        return "/submitted" in lowered_url or "/complete" in lowered_url

    if source_name == "bold_org" and "app.bold.org" in lowered_url:
        return "/submitted" in lowered_url or "/complete" in lowered_url

    return any(marker in lowered_url for marker in ("confirmation", "submitted", "success", "thank-you", "thank_you"))


def _looks_like_review_step(lowered_url: str, lowered_html: str, source_name: str) -> bool:
    if _looks_like_confirmation_page(lowered_url, lowered_html, source_name):
        return False

    if source_name == "scholarships360" and "app.scholarships360.org/dashboard/scholarships/" in lowered_url:
        return (
            "/review" in lowered_url
            or any(marker in lowered_html for marker in _REVIEW_MARKERS)
            or ("submit application" in lowered_html and "back" in lowered_html)
        )

    if source_name == "bold_org" and "app.bold.org" in lowered_url:
        return (
            "/review" in lowered_url
            or any(marker in lowered_html for marker in _REVIEW_MARKERS)
            or ("submit application" in lowered_html and "continue to review" not in lowered_html)
        )

    if source_name == "fastweb":
        return "review your answers" in lowered_html or "review application" in lowered_html

    return False


def _looks_like_application_form(lowered_html: str) -> bool:
    form_blocks = re.findall(r"<form\b.*?</form>", lowered_html, re.DOTALL)
    if not form_blocks:
        return False

    for form in form_blocks:
        has_submit_action = any(
            marker in form
            for marker in (
                "apply now",
                "submit application",
                "start application",
                "continue to review",
                "save and continue",
                "continue application",
            )
        )
        has_identity_fields = any(
            marker in form
            for marker in (
                "full name",
                "first name",
                "last name",
                "student id",
                "type=\"email\"",
                "name=\"email\"",
                "transcript",
                "resume",
                "essay",
            )
        )
        if has_submit_action and has_identity_fields:
            return True

    return False


def _is_generic_outbound(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.path.rstrip("/") in {"", "/apply", "/login", "/signup", "/register"}


def extract_application_link(url: str, html: str, source_name: str) -> str | None:
    candidates: list[tuple[int, str]] = []
    current_path = urlparse(url).path.rstrip("/")
    current_slug = current_path.split("/")[-1] if current_path else ""
    lowered_html = _normalize(html)

    for match in re.finditer(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", html, re.IGNORECASE | re.DOTALL):
        href = urljoin(url, match.group(1).strip())
        text = _normalize(re.sub(r"<[^>]+>", " ", match.group(2)))
        if not text:
            continue
        if "just published" in text or "exclusive scholarships" in text:
            continue

        score = 0
        if "quick apply" in text:
            score += 50
        if "apply now" in text or "apply as student" in text:
            score += 40
        if "get started" in text or "start application" in text:
            score += 25
        if "start applying" in text:
            score += 45
        if score == 0:
            continue
        if _is_generic_outbound(href):
            continue
        if source_name == "bold_org" and urlparse(href).netloc.endswith("bold.org") and _is_generic_outbound(href):
            continue
        if source_name == "bold_org" and urlparse(href).netloc == "app.bold.org":
            href_path = urlparse(href).path.rstrip("/")
            if "/scholarships/" in href_path and href_path.endswith(("/apply", "/review")):
                score += 80
        if source_name == "scholarships360" and urlparse(href).netloc == "app.scholarships360.org":
            if "/dashboard/scholarships/" in urlparse(href).path:
                score += 80
            if "scholarship=" in href:
                score += 10
        if source_name == "fastweb" and urlparse(href).netloc.lower() not in {"fastweb.com", "www.fastweb.com"}:
            if "provider website" in text or "website" in text or "apply" in text:
                score += 70
        if source_name == "scholarships360":
            href_path = urlparse(href).path.rstrip("/")
            if current_slug and current_slug in href_path:
                score += 30
            if "/scholarships/search/" in href_path and href_path != current_path:
                score -= 40
        candidates.append((score, href))

    if not candidates:
        if source_name == "scholarships360" and "apply through the scholarship program" in lowered_html:
            for match in re.finditer(r"<p\b[^>]*>(.*?)</p>", html, re.IGNORECASE | re.DOTALL):
                block = match.group(1)
                if "apply through the scholarship program" not in _normalize(block):
                    continue
                href_matches = list(re.finditer(r"href=[\"']([^\"']+)[\"']", block, re.IGNORECASE))
                for href_match in href_matches:
                    href = urljoin(url, href_match.group(1).strip())
                    if urlparse(href).netloc.lower() != "scholarships360.org" and not _is_generic_outbound(href):
                        return href
        if source_name == "fastweb" and "visit the provider's website" in lowered_html:
            for match in re.finditer(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", html, re.IGNORECASE | re.DOTALL):
                href = urljoin(url, match.group(1).strip())
                if urlparse(href).netloc.lower() in {"fastweb.com", "www.fastweb.com"}:
                    continue
                if not _is_generic_outbound(href):
                    return href
        return None

    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def classify_page(url: str, html: str, source_name: str) -> dict[str, object]:
    lowered_url = _normalize(url)
    lowered_html = _normalize(html)
    host = urlparse(url).netloc.lower()
    path = urlparse(url).path.rstrip("/")

    if any(marker in lowered_html for marker in _CLOSED_MARKERS):
        return {"page_kind": "closed", "is_application_target": False, "host": host}

    if _looks_like_confirmation_page(lowered_url, lowered_html, source_name):
        return {"page_kind": "confirmation", "is_application_target": False, "host": host}

    if _looks_like_review_step(lowered_url, lowered_html, source_name):
        return {"page_kind": "review", "is_application_target": True, "host": host}

    if _looks_like_application_form(lowered_html):
        return {"page_kind": "application", "is_application_target": True, "host": host}

    if _looks_like_login_page(lowered_url, lowered_html):
        return {"page_kind": "login", "is_application_target": False, "host": host}

    if _looks_like_listing_page(lowered_url, lowered_html, source_name):
        return {"page_kind": "listing", "is_application_target": False, "host": host}

    if source_name == "bold_org" and path.startswith("/scholarships/") and path not in {"", "/scholarships"}:
        return {"page_kind": "detail", "is_application_target": False, "host": host}

    if source_name in {"fastweb", "scholarships360", "scholarshipowl", "niche"}:
        return {"page_kind": "detail", "is_application_target": False, "host": host}

    return {"page_kind": "unknown", "is_application_target": False, "host": host}
