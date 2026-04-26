def _student_facts():
    return {
        "school": "University of California, Santa Cruz",
        "major": "Double major: Computer Science (B.S.) & Cognitive Science",
        "us_citizen": True,
        "state": "California",
        "year": "Sophomore",
        "pronouns": "he/him",
    }


def test_qualifies_good_fit_cs_scholarship():
    from qualification import qualify_scholarship

    scholarship = {
        "title": "Bold.org Computer Science Scholarship",
        "amount": 1000,
        "deadline": "2026-05-25",
        "eligibility": "Education Level: Undergraduate or graduate student. Field of Study: Computer Science.",
        "essay_prompt": "Describe a challenge you have overcome and how it shaped your perspective.",
        "source": "bold_org",
    }

    result = qualify_scholarship(scholarship, _student_facts())

    assert result["eligible"] is True
    assert result["needs_review"] is False
    assert result["tier"] in {"high", "medium", "low"}
    assert result["priority_score"] > 0


def test_flags_geography_mismatch_as_ineligible():
    from qualification import qualify_scholarship

    scholarship = {
        "title": "NC STEM Scholarship",
        "amount": 1000,
        "deadline": "2026-03-31",
        "eligibility": "Any high school senior, undergraduate, or graduate student pursuing a STEM degree from an accredited institution in North Carolina.",
        "essay_prompt": "Tell us about why you are pursuing a STEM degree",
        "source": "scholarships360",
    }

    result = qualify_scholarship(scholarship, _student_facts())

    assert result["eligible"] is False
    assert "north carolina" in " ".join(result["reasons"]).lower()


def test_unknown_eligibility_requires_review_instead_of_auto_qualify():
    from qualification import qualify_scholarship

    scholarship = {
        "title": "Mystery Tech Award",
        "amount": 500,
        "deadline": "2026-06-15",
        "eligibility": None,
        "essay_prompt": None,
        "source": "mystery_source",
    }

    result = qualify_scholarship(scholarship, _student_facts())

    assert result["needs_review"] is True
    assert result["eligible"] is True


def test_flags_gender_mismatch_for_women_only_scholarships():
    from qualification import qualify_scholarship

    scholarship = {
        "title": "NC STEM Scholarship for Women",
        "amount": 1000,
        "deadline": "2026-03-31",
        "eligibility": "Any undergraduate female student pursuing a STEM degree is eligible.",
        "essay_prompt": "Tell us about why you are pursuing a STEM degree",
        "source": "scholarships360",
    }

    result = qualify_scholarship(scholarship, _student_facts())

    assert result["eligible"] is False
    assert "women" in " ".join(result["reasons"]).lower()


def test_verified_real_target_outranks_unverified_aggregator_directory_lead():
    from qualification import qualify_scholarship

    verified = qualify_scholarship(
        {
            "title": "University Foundation STEM Scholarship",
            "amount": 1000,
            "deadline": "2027-04-15",
            "eligibility": "Undergraduate students studying computer science or STEM.",
            "essay_prompt": None,
            "source": "scholarships360",
            "verified_live_url": "https://foundation.example.edu/apply/stem-scholarship",
            "url_status": "verified",
        },
        _student_facts(),
    )
    unverified = qualify_scholarship(
        {
            "title": "Directory Lead",
            "amount": 1000,
            "deadline": "2027-04-15",
            "eligibility": "Undergraduate students studying computer science or STEM.",
            "essay_prompt": None,
            "source": "scholarships360",
            "application_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
            "url_status": "research_needed",
        },
        _student_facts(),
    )

    assert verified["priority_score"] > unverified["priority_score"]


def test_login_required_aggregator_pages_take_a_priority_penalty():
    from qualification import qualify_scholarship

    login_required = qualify_scholarship(
        {
            "title": "Aggregator Login Gate",
            "amount": 1000,
            "deadline": "2027-04-15",
            "eligibility": "Undergraduate students studying computer science or STEM.",
            "essay_prompt": None,
            "source": "bold_org",
            "url_status": "login_required",
        },
        _student_facts(),
    )
    verified = qualify_scholarship(
        {
            "title": "Verified Application",
            "amount": 1000,
            "deadline": "2027-04-15",
            "eligibility": "Undergraduate students studying computer science or STEM.",
            "essay_prompt": None,
            "source": "bold_org",
            "verified_live_url": "https://apply.bold.org/scholarship/123",
            "url_status": "verified",
        },
        _student_facts(),
    )

    assert verified["priority_score"] > login_required["priority_score"]


def test_bold_detail_page_with_high_school_only_eligibility_is_ineligible():
    from qualification import qualify_scholarship

    scholarship = {
        "title": "Justin Moeller Memorial Scholarship",
        "amount": 1000,
        "deadline": "2026-06-01",
        "eligibility": "Open to high school seniors only. Applicants must be graduating in 2026.",
        "description": "Open to high school seniors only. Applicants must be graduating in 2026.",
        "essay_prompt": None,
        "source": "bold_org",
        "url_status": "login_required",
        "detail_url": "https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
    }

    result = qualify_scholarship(scholarship, _student_facts())

    assert result["eligible"] is False
    assert any("education" in reason.lower() or "high school" in reason.lower() for reason in result["reasons"])


def test_no_essay_verified_targets_score_higher_than_essay_or_login_heavy_items():
    from qualification import qualify_scholarship

    base = {
        "title": "Comparable Scholarship",
        "amount": 2500,
        "deadline": "2027-04-15",
        "eligibility": "Undergraduate students studying computer science or STEM.",
        "source": "bold_org",
    }
    verified_no_essay = qualify_scholarship(
        {**base, "essay_prompt": None, "verified_live_url": "https://apply.example.org/scholarship", "url_status": "verified"},
        _student_facts(),
    )
    essay_heavy = qualify_scholarship(
        {**base, "essay_prompt": "Write a 500-word essay about your goals.", "url_status": "verified"},
        _student_facts(),
    )
    login_required = qualify_scholarship(
        {**base, "essay_prompt": None, "url_status": "login_required"},
        _student_facts(),
    )

    assert verified_no_essay["priority_score"] > essay_heavy["priority_score"]
    assert verified_no_essay["priority_score"] > login_required["priority_score"]


def test_past_deadline_marks_scholarship_ineligible():
    from qualification import qualify_scholarship

    scholarship = {
        "title": "Expired STEM Scholarship",
        "amount": 1500,
        "deadline": "2020-01-01",
        "eligibility": "Undergraduate students studying computer science or STEM.",
        "essay_prompt": None,
        "source": "scholarships360",
    }

    result = qualify_scholarship(scholarship, _student_facts())

    assert result["eligible"] is False
    assert any("deadline" in reason.lower() or "expired" in reason.lower() for reason in result["reasons"])


# ── New tests for assign_tier and check_eligibility ──────────


def test_assign_tier_high():
    from qualification import assign_tier

    assert assign_tier(85) == "high"


def test_assign_tier_medium():
    from qualification import assign_tier

    assert assign_tier(65) == "medium"


def test_assign_tier_low():
    from qualification import assign_tier

    assert assign_tier(30) == "low"


def test_assign_tier_boundary():
    from qualification import assign_tier

    assert assign_tier(80) == "high"
    assert assign_tier(50) == "medium"
    assert assign_tier(0) == "low"


def test_check_eligibility_gpa_too_low():
    from qualification import check_eligibility

    scholarship = {"minimum_gpa": 3.5}
    profile = {"gpa": 3.0}
    result = check_eligibility(scholarship, profile)
    assert result["eligible"] is False
    assert any("GPA" in r for r in result["reasons"])


def test_check_eligibility_gpa_met():
    from qualification import check_eligibility

    scholarship = {"minimum_gpa": 3.0}
    profile = {"gpa": 3.5}
    result = check_eligibility(scholarship, profile)
    assert result["eligible"] is True


def test_check_eligibility_no_requirements():
    from qualification import check_eligibility

    result = check_eligibility({}, {})
    assert result["eligible"] is True
    assert result["reasons"] == []


def test_check_eligibility_citizenship():
    from qualification import check_eligibility

    scholarship = {"citizenship_requirement": "us citizen,permanent resident"}
    profile = {"citizenship_status": "us citizen"}
    result = check_eligibility(scholarship, profile)
    assert result["eligible"] is True


def test_check_eligibility_citizenship_denied():
    from qualification import check_eligibility

    scholarship = {"citizenship_requirement": "us citizen"}
    profile = {"citizenship_status": "international"}
    result = check_eligibility(scholarship, profile)
    assert result["eligible"] is False


def test_check_eligibility_enrollment_mismatch():
    from qualification import check_eligibility

    scholarship = {"enrollment_status": "full-time"}
    profile = {"enrollment_status": "part-time"}
    result = check_eligibility(scholarship, profile)
    assert result["eligible"] is False
    assert any("enrollment" in r.lower() for r in result["reasons"])


def test_check_eligibility_citizenship_any():
    from qualification import check_eligibility

    scholarship = {"citizenship_requirement": "any"}
    profile = {"citizenship_status": "international"}
    result = check_eligibility(scholarship, profile)
    assert result["eligible"] is True


def test_ineligible_scholarship_gets_ineligible_tier_and_zero_score():
    from qualification import qualify_scholarship

    scholarship = {
        "title": "Women in STEM",
        "amount": 1000,
        "deadline": "2026-05-01",
        "eligibility": "For women only.",
        "source": "bold_org",
    }
    result = qualify_scholarship(scholarship, _student_facts())
    assert result["eligible"] is False
    assert result["tier"] == "ineligible"
    assert result["priority_score"] == 0.0


def test_eligible_scholarship_uses_assign_tier():
    from qualification import qualify_scholarship, assign_tier

    scholarship = {
        "title": "CS Scholarship",
        "amount": 5000,
        "deadline": "2026-08-01",
        "eligibility": "Undergraduate students studying computer science or STEM.",
        "essay_prompt": None,
        "source": "foundation",
        "verified_live_url": "https://university.edu/apply",
        "url_status": "verified",
    }
    result = qualify_scholarship(scholarship, _student_facts())
    assert result["eligible"] is True
    assert result["tier"] == assign_tier(result["priority_score"])
