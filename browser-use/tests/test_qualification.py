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
    assert result["tier"] in {"tier_a", "tier_b", "tier_c"}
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
            "deadline": "2026-04-15",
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
            "deadline": "2026-04-15",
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
            "deadline": "2026-04-15",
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
            "deadline": "2026-04-15",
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
        "deadline": "2026-04-15",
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
