"""Standalone logic verification for canonicalize_url and find_similar_answers.
Run: python verify_logic.py
"""
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
import hashlib
import re

_TRACKING = frozenset([
    "utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term",
    "utm_id", "utm_referrer", "ref", "referral", "fbclid", "gclid",
    "msclkid", "hsa_acc", "mc_cid", "mc_eid",
])

STOPWORDS = {
    "a", "an", "and", "the", "to", "of", "in", "at", "on", "for", "with",
    "that", "this", "it", "is", "are", "be", "as", "my", "i", "me", "or",
    "through", "from", "into", "about", "their", "your", "our",
}


def canonicalize_url(url):
    if not url:
        return ""
    p = urlparse(url)
    if p.query:
        qs = parse_qs(p.query, keep_blank_values=True)
        cleaned = {k: v for k, v in qs.items() if k.lower() not in _TRACKING}
        new_q = urlencode(cleaned, doseq=True)
    else:
        new_q = ""
    path = p.path.rstrip("/") or "/"
    return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", new_q, ""))


def normalize_title(v):
    return re.sub(r"[^a-z0-9]+", " ", str(v or "").lower()).strip()


def canonical_scholarship_fingerprint(title, sponsor, target_url, deadline):
    n_url = canonicalize_url(target_url)
    n_title = normalize_title(title)
    n_sponsor = normalize_title(sponsor or "")
    return hashlib.sha256(
        f"{n_sponsor}|{n_title}|{n_url}|{deadline or ''}".encode()
    ).hexdigest()


def _prompt_tokens(text):
    return {
        t for t in re.findall(r"[a-z0-9']+", text.lower())
        if t not in STOPWORDS and len(t) > 2
    }


def _jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def find_similar_answers(prompt, answer_bank, threshold=0.92):
    prompt_tok = _prompt_tokens(prompt)
    if not prompt_tok:
        return None
    best_entry = None
    best_score = 0.0
    for entry in answer_bank:
        candidate_text = " ".join([
            str(entry.get("theme") or ""),
            str(entry.get("story_summary") or ""),
            str(entry.get("excerpt") or ""),
        ])
        score = _jaccard(prompt_tok, _prompt_tokens(candidate_text))
        if score > best_score:
            best_score = score
            best_entry = entry
    return best_entry if best_score >= threshold else None


failures = []


def check(name, condition, detail=""):
    if condition:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}: {detail}")
        failures.append(name)


# ── canonicalize_url ──────────────────────────────────────────────────────────
print("\n[canonicalize_url]")
r = canonicalize_url("https://bold.org/scholarships/test/?utm_source=email&utm_medium=cpc")
check("strip UTM params", "utm_source" not in r and "utm_medium" not in r, r)

r = canonicalize_url("https://apply.x.com/s?scholarship_id=123&step=2")
check("preserve meaningful params", "scholarship_id=123" in r and "step=2" in r, r)

r = canonicalize_url("https://bold.org/s/?fbclid=abc&ref=partner")
check("strip fbclid and ref", "fbclid" not in r and "ref" not in r, r)

check("none -> empty", canonicalize_url(None) == "")
check("empty -> empty", canonicalize_url("") == "")

r = canonicalize_url("HTTPS://BOLD.ORG/Scholarships/Test/")
check("lowercase scheme+host", r.startswith("https://bold.org/"), r)


# ── dedup fingerprint ─────────────────────────────────────────────────────────
print("\n[dedup fingerprint]")
fp1 = canonical_scholarship_fingerprint(
    "Test Award", "ACME Foundation",
    "https://bold.org/scholarships/test/?utm_source=email", "2026-12-01"
)
fp2 = canonical_scholarship_fingerprint(
    "Test Award", "ACME Foundation",
    "https://bold.org/scholarships/test/?utm_source=facebook", "2026-12-01"
)
check("same scholarship, different UTM -> same fingerprint", fp1 == fp2, f"{fp1} vs {fp2}")


# ── find_similar_answers ──────────────────────────────────────────────────────
print("\n[find_similar_answers]")
prompt = "Why are you pursuing computer science and what are your technology career goals?"
bank = [
    {
        "theme": "why_cs",
        "story_summary": "Pursuing computer science technology career goals",
        "excerpt": "Why are you pursuing computer science and what are your technology career goals",
        "style_notes": [],
    },
    {
        "theme": "community_impact",
        "story_summary": "Volunteering at the shelter helped others",
        "excerpt": "Community service and fundraising changed my perspective",
        "style_notes": [],
    },
]
result = find_similar_answers(prompt, bank, threshold=0.5)
check("returns match above threshold", result is not None and result["theme"] == "why_cs", str(result))

prompt2 = "Describe a challenge you overcame and how it shaped your character."
bank2 = [{"theme": "why_cs", "story_summary": "Passion for programming AI", "excerpt": "computer science application", "style_notes": []}]
result2 = find_similar_answers(prompt2, bank2, threshold=0.92)
check("returns None below threshold", result2 is None, str(result2))

check("empty prompt -> None", find_similar_answers("", bank) is None)


# ── telegram_poller parse_command ─────────────────────────────────────────────
print("\n[telegram_poller.parse_command]")

import re as re2
UUID_RE = re2.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re2.IGNORECASE)
APPROVE_RE = re2.compile(r"/review/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/approve", re2.IGNORECASE)
DENY_RE = re2.compile(r"/review/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/deny", re2.IGNORECASE)


def parse_command(text):
    text = text.strip()
    if text.lower() in {"/status", "/status@scoutscholarbot"}:
        return {"action": "status"}
    m = APPROVE_RE.search(text)
    if m:
        return {"action": "approve", "preparation_id": m.group(1)}
    m = DENY_RE.search(text)
    if m:
        return {"action": "deny", "preparation_id": m.group(1)}
    return None


r1 = parse_command("http://localhost:8001/review/3fa85f64-5717-4562-b3fc-2c963f66afa6/approve")
check("approve URL parsed", r1 and r1["action"] == "approve" and r1["preparation_id"] == "3fa85f64-5717-4562-b3fc-2c963f66afa6", str(r1))

r2 = parse_command("http://host/review/aaaabbbb-cccc-dddd-eeee-ffffffffffff/deny")
check("deny URL parsed", r2 and r2["action"] == "deny", str(r2))

r3 = parse_command("/status")
check("/status command", r3 and r3["action"] == "status", str(r3))

check("unrelated text -> None", parse_command("hello there") is None)
check("empty text -> None", parse_command("") is None)


# ── Summary ───────────────────────────────────────────────────────────────────
print(f"\n{'='*50}")
if failures:
    print(f"FAILED: {', '.join(failures)}")
else:
    print("ALL ASSERTIONS PASS")
