from pathlib import Path


def _essay_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "obsidian-vault/01-Essays"


def test_builds_answer_bank_from_existing_essays():
    from answer_bank import build_answer_bank

    entries = build_answer_bank(_essay_dir())

    assert len(entries) >= 4
    themes = {entry["theme"] for entry in entries}
    assert "why_cs" in themes
    assert "community_impact" in themes
    assert "educational_barrier" in themes
    assert all(entry["source_path"].endswith(".md") for entry in entries)


def test_answer_bank_entries_are_structured_story_records():
    from answer_bank import build_answer_bank

    entries = build_answer_bank(_essay_dir())
    entry = next(item for item in entries if item["theme"] == "why_cs")

    assert entry["story_summary"]
    assert isinstance(entry["story_beats"], list)
    assert entry["story_beats"]
    assert isinstance(entry["style_notes"], list)
    assert entry["style_notes"]
    assert entry["outcome"]
    assert "source_path" in entry
    assert isinstance(entry["tags"], list)
    assert "excerpt" in entry
