from pathlib import Path


def _profile_path() -> Path:
    return Path(__file__).resolve().parents[2] / "obsidian-vault/00-Profile/profile-summary.md"


def test_fact_ledger_prefers_atomic_claims_over_long_prose():
    from fact_ledger import extract_fact_records

    records = extract_fact_records(
        _profile_path().read_text(),
        source_path="obsidian-vault/00-Profile/profile-summary.md",
    )
    record_map = {record["key"]: record["value"] for record in records}

    assert "background_1" not in record_map
    assert "career_goals" not in record_map
    assert record_map["cs_origin"].startswith("Built")
    assert "artificial intelligence" in record_map["career_goal_focus"].lower()
    assert record_map["career_goal_short_term"]


def test_fact_ledger_extracts_contact_fields_from_profile():
    from fact_ledger import extract_fact_records

    records = extract_fact_records(
        _profile_path().read_text(),
        source_path="obsidian-vault/00-Profile/profile-summary.md",
    )
    record_map = {record["key"]: record["value"] for record in records}

    assert record_map["phone"] == "5551234567"
    assert record_map["linkedin_url"] == "https://www.linkedin.com/in/your-username/"


def test_fact_ledger_records_use_unique_keys():
    from fact_ledger import extract_fact_records

    records = extract_fact_records(
        _profile_path().read_text(),
        source_path="obsidian-vault/00-Profile/profile-summary.md",
    )
    keys = [record["key"] for record in records]

    assert len(keys) == len(set(keys))
