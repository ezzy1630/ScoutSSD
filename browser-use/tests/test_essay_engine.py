from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _profile_path() -> Path:
    return _repo_root() / "obsidian-vault/00-Profile/profile-summary.md"


def _essay_dir() -> Path:
    return _repo_root() / "obsidian-vault/01-Essays"


def test_classifies_common_essay_prompt():
    from essay_engine import classify_prompt

    assert classify_prompt("Tell us about why you are pursuing a Computer Science degree") == "why_cs"


def test_builds_grounded_outline_with_supporting_references():
    from answer_bank import build_answer_bank
    from essay_engine import build_grounded_outline
    from fact_ledger import extract_fact_records

    facts = extract_fact_records(
        _profile_path().read_text(),
        source_path="obsidian-vault/00-Profile/profile-summary.md",
    )
    bank = build_answer_bank(_essay_dir())

    outline = build_grounded_outline(
        "Tell us about why you are pursuing a Computer Science degree",
        facts,
        bank,
    )

    assert outline["theme"] == "why_cs"
    assert outline["fact_support"]
    assert outline["story_candidates"]
    assert outline["style_notes"]


def test_truth_check_flags_unsupported_claims():
    from essay_engine import truth_check_draft

    supported_phrases = [
        "University of California, Santa Cruz",
        "Computer Science",
        "Cognitive Science",
        "Target",
    ]
    draft = (
        "I study Computer Science at the University of California, Santa Cruz. "
        "I also won a robotics state championship that changed my life."
    )

    result = truth_check_draft(draft, supported_phrases)

    assert result["ready"] is False
    assert result["unsupported_sentences"]


def test_compose_grounded_draft_uses_first_person_and_profile_goals():
    from answer_bank import build_answer_bank
    from essay_engine import build_grounded_outline, compose_grounded_draft, score_source_overlap
    from fact_ledger import extract_fact_records

    facts = extract_fact_records(
        _profile_path().read_text(),
        source_path="obsidian-vault/00-Profile/profile-summary.md",
    )
    fact_map = {record["key"]: record["value"] for record in facts}
    bank = build_answer_bank(_essay_dir())
    outline = build_grounded_outline(
        "Tell us about why you are pursuing a Computer Science degree",
        facts,
        bank,
    )

    draft = compose_grounded_draft(
        "Tell us about why you are pursuing a Computer Science degree",
        outline,
        fact_map,
    )

    assert "I study" in draft or "I am pursuing" in draft
    assert "University of California, Santa Cruz" in draft
    assert "artificial intelligence" in draft.lower()
    assert "Where you come from:" not in draft

    source_path = _essay_dir() / "Why are you interested in the major you indicated as your first-choice major?.md"
    if not source_path.exists():
        source_path = _essay_dir() / "Why are you interested in the major you indicated as your first-choice major_.md"
    source_text = source_path.read_text(encoding="utf-8")
    overlap = score_source_overlap(draft, [source_text])

    assert overlap["blocked"] is False
    assert overlap["max_ngram_overlap"] < 0.35
    assert overlap["reused_sentences"] == []


def test_find_similar_answers_returns_match_above_threshold():
    from essay_engine import find_similar_answers

    # Build a bank entry whose content is nearly identical to the prompt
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
    result = find_similar_answers(prompt, bank, threshold=0.5)  # Lower threshold for unit test

    assert result is not None
    assert result["theme"] == "why_cs"


def test_find_similar_answers_returns_none_below_threshold():
    from essay_engine import find_similar_answers

    prompt = "Describe a challenge you overcame and how it shaped your character."
    bank = [
        {
            "theme": "why_cs",
            "story_summary": "Passion for programming and AI systems",
            "excerpt": "I discovered my love for computer science when I built my first application",
            "style_notes": [],
        },
    ]
    result = find_similar_answers(prompt, bank, threshold=0.92)

    assert result is None


def test_build_grounded_outline_sets_reused_flag():
    from essay_engine import build_grounded_outline

    # Very similar prompt + bank entry → reused_from_answer_bank=True
    prompt = "Tell us why computer science excites you and your career goals"
    bank = [
        {
            "theme": "why_cs",
            "story_summary": "Computer science excites career goals technology",
            "excerpt": "Tell us why computer science excites you and your career goals in the field",
            "style_notes": ["concise"],
        }
    ]
    outline = build_grounded_outline(prompt, [], bank, similarity_threshold=0.3)

    # With very low threshold, should find a match
    assert "reused_from_answer_bank" in outline
