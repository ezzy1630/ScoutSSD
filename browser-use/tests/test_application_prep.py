def _fact_map():
    return {
        "full_name": "Your Name",
        "email": "your.email@example.com",
        "phone": "5551234567",
        "linkedin_url": "https://www.linkedin.com/in/your-username/",
        "university": "University of California, Santa Cruz",
        "major": "Double major: Computer Science (B.S.) & Cognitive Science",
        "university_gpa": "3.4",
        "citizenship_status": "US Citizen",
    }


def test_builds_canonical_application_fields_from_facts():
    from application_prep import build_canonical_fields

    fields = build_canonical_fields(_fact_map())
    field_map = {field["field_name"]: field for field in fields}

    assert field_map["full_name"]["value"] == "Your Name"
    assert field_map["email"]["value"] == "your.email@example.com"
    assert field_map["phone"]["value"] == "5551234567"
    assert field_map["linkedin_url"]["value"] == "https://www.linkedin.com/in/your-username/"
    assert field_map["university"]["value"] == "University of California, Santa Cruz"
    assert field_map["major"]["source_type"] == "fact_ledger"


def test_marks_missing_required_data_as_blocker():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email", "essay"],
        available_fields={"full_name": "Your Name", "email": "your.email@example.com"},
        essay_ready=False,
        screenshots=[],
    )

    assert summary["status"] == "blocked_action_needed"
    assert "essay" in summary["missing_requirements"]


def test_only_ready_for_review_when_required_artifacts_exist():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email"],
        available_fields={"full_name": "Your Name", "email": "your.email@example.com"},
        essay_ready=True,
        screenshots=["/tmp/review.png"],
        verified_live_url="https://example.com/apply",
        url_status="verified",
    )

    assert summary["status"] == "ready_for_review"
    assert summary["readiness_score"] > 0
    assert summary["approval_mode"] == "batch"


def test_missing_screenshot_does_not_block_review_if_required_content_is_ready():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email", "essay"],
        available_fields={
            "full_name": "Your Name",
            "email": "your.email@example.com",
            "essay": "Grounded draft text",
        },
        essay_ready=True,
        screenshots=[],
        verified_live_url="https://example.com/apply",
        url_status="verified",
    )

    assert summary["status"] == "ready_for_review"
    assert summary["screenshot_pending"] is True
    assert summary["approval_mode"] == "individual"


def test_verified_content_without_live_url_stays_research_ready():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email", "essay"],
        available_fields={
            "full_name": "Your Name",
            "email": "your.email@example.com",
            "essay": "Grounded draft text",
        },
        essay_ready=True,
        screenshots=["/tmp/review.png"],
    )

    assert summary["status"] == "research_ready"
    assert summary["approval_mode"] is None


def test_dead_url_blocks_review_even_when_content_is_ready():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email"],
        available_fields={
            "full_name": "Your Name",
            "email": "your.email@example.com",
        },
        essay_ready=True,
        screenshots=["/tmp/review.png"],
        url_status="dead",
    )

    assert summary["status"] == "blocked_action_needed"
    assert summary["approval_mode"] is None


def test_verified_application_with_missing_field_becomes_ready_except_for_missing_items():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email", "school"],
        available_fields={
            "full_name": "Your Name",
            "email": "your.email@example.com",
        },
        essay_ready=True,
        screenshots=["/tmp/review.png"],
        verified_live_url="https://example.com/apply",
        url_status="verified",
    )

    assert summary["status"] == "blocked_action_needed"
    assert summary["ready_except_for"] == ["school"]
    assert summary["approval_mode"] is None


def test_login_required_preparation_uses_auth_blocker_category():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email"],
        available_fields={
            "full_name": "Your Name",
            "email": "your.email@example.com",
        },
        essay_ready=True,
        screenshots=[],
        verified_live_url=None,
        url_status="login_required",
    )

    assert summary["status"] == "blocked_action_needed"
    assert summary["blocker_category"] == "auth_required"


def test_missing_required_data_uses_missing_fields_blocker_category():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email", "school"],
        available_fields={
            "full_name": "Your Name",
            "email": "your.email@example.com",
        },
        essay_ready=True,
        screenshots=[],
        verified_live_url="https://example.com/apply",
        url_status="verified",
    )

    assert summary["blocker_category"] == "missing_fields"


def test_missing_documents_and_recommenders_get_specific_blocker_categories():
    from application_prep import summarize_preparation

    document_summary = summarize_preparation(
        required_fields=["full_name", "resume", "transcript"],
        available_fields={"full_name": "Your Name"},
        essay_ready=True,
        screenshots=[],
        verified_live_url="https://example.com/apply",
        url_status="verified",
    )
    recommender_summary = summarize_preparation(
        required_fields=["full_name", "recommendation_letter"],
        available_fields={"full_name": "Your Name"},
        essay_ready=True,
        screenshots=[],
        verified_live_url="https://example.com/apply",
        url_status="verified",
    )
    identity_summary = summarize_preparation(
        required_fields=["full_name", "government_id"],
        available_fields={"full_name": "Your Name"},
        essay_ready=True,
        screenshots=[],
        verified_live_url="https://example.com/apply",
        url_status="verified",
    )

    assert document_summary["blocker_category"] == "missing_documents"
    assert recommender_summary["blocker_category"] == "recommender_required"
    assert identity_summary["blocker_category"] == "identity_required"


def test_manual_review_can_be_requested_explicitly():
    from application_prep import summarize_preparation

    summary = summarize_preparation(
        required_fields=["full_name", "email"],
        available_fields={"full_name": "Your Name", "email": "your.email@example.com"},
        essay_ready=True,
        screenshots=["/tmp/review.png"],
        verified_live_url="https://example.com/apply",
        url_status="verified",
        manual_review_required=True,
    )

    assert summary["status"] == "blocked_action_needed"
    assert summary["blocker_category"] == "manual_review"


def test_canonical_fields_count():
    from application_prep import CANONICAL_FIELDS

    assert len(CANONICAL_FIELDS) >= 25, f"Expected >= 25 canonical fields, got {len(CANONICAL_FIELDS)}"


def test_canonical_fields_has_key_fields():
    from application_prep import CANONICAL_FIELDS

    required = [
        "full_name", "email", "university", "major",
        "personal_statement_prompt", "personal_statement_response",
    ]
    for field in required:
        assert field in CANONICAL_FIELDS, f"Missing canonical field: {field}"


def test_save_preparation_field_rejects_unknown():
    import pytest
    from application_prep import save_preparation_field

    with pytest.raises(ValueError, match="Unknown field"):
        save_preparation_field("test-id", "invalid_field_name", "value")


def test_readiness_score_capped_at_100():
    from application_prep import CANONICAL_FIELDS, calculate_readiness_score

    full_prep = {f: "test_value" for f in CANONICAL_FIELDS}
    score = calculate_readiness_score(full_prep, has_screenshots=True)
    assert score <= 100, f"Readiness score {score} exceeds 100"
    assert score >= 0, f"Readiness score {score} is negative"


def test_readiness_score_never_negative():
    from application_prep import calculate_readiness_score

    score = calculate_readiness_score({}, missing_count=10, has_screenshots=False)
    assert score >= 0, f"Readiness score {score} is negative"


def test_readiness_score_with_screenshots_cannot_exceed_100():
    from application_prep import calculate_readiness_score

    score = calculate_readiness_score({"a": 1, "b": 2}, missing_count=0, has_screenshots=True)
    assert score == 100


def test_legacy_field_mapping_in_build_canonical_fields():
    from application_prep import build_canonical_fields

    legacy_map = {"school": "UCSC", "gpa": "3.8", "us_citizen": True, "full_name": "Test User"}
    fields = build_canonical_fields(legacy_map)
    field_map = {f["field_name"]: f for f in fields}
    assert field_map["university"]["value"] == "UCSC"
    assert field_map["university_gpa"]["value"] == "3.8"
    assert field_map["citizenship_status"]["value"] is True
