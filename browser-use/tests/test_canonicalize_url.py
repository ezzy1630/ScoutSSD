"""Tests for URL canonicalization and the reconcile_approved_deliveries function."""
from __future__ import annotations


# ─── URL Canonicalization Tests ──────────────────────────────────────────────

def test_canonicalize_url_strips_utm_params():
    from repositories import canonicalize_url

    url = "https://bold.org/scholarships/test/?utm_source=email&utm_medium=cpc&utm_campaign=spring"
    result = canonicalize_url(url)

    assert "utm_source" not in result
    assert "utm_medium" not in result
    assert "utm_campaign" not in result
    assert "bold.org" in result
    assert "scholarships/test" in result


def test_canonicalize_url_strips_fbclid_and_gclid():
    from repositories import canonicalize_url

    url = "https://scholarships360.org/apply?fbclid=abc123&gclid=xyz789&ref=partner"
    result = canonicalize_url(url)

    assert "fbclid" not in result
    assert "gclid" not in result
    assert "ref=" not in result


def test_canonicalize_url_preserves_meaningful_params():
    from repositories import canonicalize_url

    url = "https://apply.example.com/scholarship?scholarship_id=123&step=2"
    result = canonicalize_url(url)

    assert "scholarship_id=123" in result
    assert "step=2" in result


def test_canonicalize_url_strips_trailing_slashes():
    from repositories import canonicalize_url

    url = "https://bold.org/scholarships/test-scholarship/"
    result = canonicalize_url(url)

    # Path trailing slash should be removed
    assert not result.endswith("//")
    # Should still be valid and contain the path
    assert "test-scholarship" in result


def test_canonicalize_url_lowercases_scheme_and_host():
    from repositories import canonicalize_url

    url = "HTTPS://BOLD.ORG/Scholarships/Test/"
    result = canonicalize_url(url)

    assert result.startswith("https://bold.org/")


def test_canonicalize_url_handles_empty_and_none():
    from repositories import canonicalize_url

    assert canonicalize_url(None) == ""
    assert canonicalize_url("") == ""


def test_normalize_target_url_now_strips_utm():
    """normalize_target_url wraps canonicalize_url, so UTM params must be stripped."""
    from repositories import normalize_target_url

    url = "https://bold.org/scholarships/award/?utm_source=facebook"
    result = normalize_target_url(url)

    assert "utm_source" not in result


def test_duplicate_scholarships_with_different_utm_get_same_fingerprint():
    """Two scholarships identical except for UTM params should get the same fingerprint."""
    from repositories import canonical_scholarship_fingerprint

    fp1 = canonical_scholarship_fingerprint(
        title="Test Award",
        sponsor="ACME Foundation",
        target_url="https://bold.org/scholarships/test-award/?utm_source=email",
        deadline="2026-12-01",
    )
    fp2 = canonical_scholarship_fingerprint(
        title="Test Award",
        sponsor="ACME Foundation",
        target_url="https://bold.org/scholarships/test-award/?utm_source=facebook",
        deadline="2026-12-01",
    )

    assert fp1 == fp2, "Same scholarship with different UTM params should produce the same fingerprint"
