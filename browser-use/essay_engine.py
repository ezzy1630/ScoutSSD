from __future__ import annotations

import re
from typing import Dict, Iterable, List, Sequence


STOPWORDS = {
    "a", "an", "and", "the", "to", "of", "in", "at", "on", "for", "with",
    "that", "this", "it", "is", "are", "be", "as", "my", "i", "me", "or",
    "through", "from", "into", "about", "their", "your", "our",
}


def _prompt_tokens(text: str) -> set[str]:
    """Meaningful token set for a prompt string (reuses STOPWORDS filter)."""
    return {
        token
        for token in re.findall(r"[a-z0-9']+", text.lower())
        if token not in STOPWORDS and len(token) > 2
    }


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def find_similar_answers(
    prompt: str,
    answer_bank: Iterable[Dict[str, object]],
    threshold: float = 0.92,
) -> Dict[str, object] | None:
    """Return the highest-similarity answer bank entry if above threshold, else None.

    Similarity is Jaccard overlap between meaningful tokens of the prompt
    and tokens of theme + excerpt for each entry. This avoids re-generating
    an essay when a semantically duplicate prompt already has a stored answer.
    """
    prompt_tok = _prompt_tokens(prompt)
    if not prompt_tok:
        return None

    best_entry: Dict[str, object] | None = None
    best_score = 0.0

    for entry in answer_bank:
        candidate_text = " ".join([
            str(entry.get("theme") or ""),
            str(entry.get("story_summary") or ""),
            str(entry.get("excerpt") or ""),
        ])
        candidate_tok = _prompt_tokens(candidate_text)
        score = _jaccard(prompt_tok, candidate_tok)
        if score > best_score:
            best_score = score
            best_entry = entry

    if best_score >= threshold and best_entry is not None:
        return best_entry
    return None


def classify_prompt(prompt: str) -> str:
    lowered = prompt.lower()
    if "why" in lowered and "computer science" in lowered:
        return "why_cs"
    if "impact on others" in lowered or "make an impact" in lowered or "community" in lowered or "better place" in lowered:
        return "community_impact"
    if "innovation" in lowered or "creative" in lowered:
        return "creative_side"
    if "talent" in lowered or "skill" in lowered or "lead" in lowered:
        return "leadership"
    if "challenge" in lowered or "barrier" in lowered:
        return "educational_barrier"
    return "general"


def build_grounded_outline(
    prompt: str,
    facts: Iterable[Dict[str, object]],
    answer_bank: Iterable[Dict[str, object]],
    *,
    similarity_threshold: float = 0.92,
) -> Dict[str, object]:
    # ── Answer bank reuse: if a near-identical prompt already has a stored answer,
    # short-circuit and return it as the primary story candidate to avoid re-generating.
    answer_bank_list = list(answer_bank)
    reused = find_similar_answers(prompt, answer_bank_list, threshold=similarity_threshold)
    if reused:
        story_candidates = [reused]
        style_notes = sorted(reused.get("style_notes", []))
        theme = classify_prompt(prompt)
        relevant_fact_keys = {
            "why_cs": {"major", "school", "cs_origin", "technology_interest", "career_goal_focus", "career_goal_long_term", "career_goal_short_term"},
            "community_impact": {"major", "school", "community_service_hours", "fundraising_total", "leadership_budget_scope", "career_goal_long_term"},
            "creative_side": {"major", "school", "technology_interest", "career_goal_focus"},
            "educational_barrier": {"school", "major", "moved_frequently", "financial_hardship", "career_goal_short_term"},
            "leadership": {"school", "major", "leadership_budget_scope", "community_service_hours", "career_goal_long_term"},
            "general": {"school", "major", "career_goal_focus", "career_goal_long_term", "career_goal_short_term"},
        }
        fact_list = list(facts)
        fact_support = [record for record in fact_list if str(record.get("key")) in relevant_fact_keys.get(theme, set())]
        return {
            "theme": theme,
            "fact_support": fact_support[:8],
            "story_candidates": story_candidates,
            "style_notes": style_notes,
            "reused_from_answer_bank": True,
        }

    theme = classify_prompt(prompt)
    relevant_fact_keys = {
        "why_cs": {"major", "school", "cs_origin", "technology_interest", "career_goal_focus", "career_goal_long_term", "career_goal_short_term"},
        "community_impact": {"major", "school", "community_service_hours", "fundraising_total", "leadership_budget_scope", "career_goal_long_term"},
        "creative_side": {"major", "school", "technology_interest", "career_goal_focus"},
        "educational_barrier": {"school", "major", "moved_frequently", "financial_hardship", "career_goal_short_term"},
        "leadership": {"school", "major", "leadership_budget_scope", "community_service_hours", "career_goal_long_term"},
        "general": {"school", "major", "career_goal_focus", "career_goal_long_term", "career_goal_short_term"},
    }
    related_themes = {
        "why_cs": {"why_cs", "personal_story", "creative_side"},
        "community_impact": {"community_impact", "leadership", "personal_story"},
        "creative_side": {"creative_side", "why_cs", "personal_story"},
        "educational_barrier": {"educational_barrier", "personal_story"},
        "leadership": {"leadership", "community_impact", "personal_story"},
        "general": {"personal_story", "why_cs", "community_impact"},
    }
    fact_list = list(facts)
    fact_support = [record for record in fact_list if str(record.get("key")) in relevant_fact_keys.get(theme, set())]
    story_candidates = [entry for entry in answer_bank_list if entry["theme"] in related_themes.get(theme, {"general"})]
    style_notes = sorted({note for entry in story_candidates for note in entry.get("style_notes", [])})
    return {
        "theme": theme,
        "fact_support": fact_support[:8],
        "story_candidates": story_candidates[:3],
        "style_notes": style_notes,
        "reused_from_answer_bank": False,
    }


def truth_check_draft(draft: str, supported_phrases: Iterable[str]) -> Dict[str, object]:
    supported = [phrase.lower() for phrase in supported_phrases if phrase]
    unsupported_sentences: List[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", draft.strip()):
        stripped = sentence.strip()
        if not stripped:
            continue
        lowered = stripped.lower()
        if any(phrase in lowered or lowered in phrase for phrase in supported):
            continue
        sentence_tokens = _meaningful_tokens(lowered)
        if any(_token_overlap(sentence_tokens, _meaningful_tokens(phrase)) >= 0.5 for phrase in supported):
            continue
        unsupported_sentences.append(stripped)
    return {
        "ready": not unsupported_sentences,
        "unsupported_sentences": unsupported_sentences,
    }


def _meaningful_tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9']+", text.lower())
        if token not in STOPWORDS and len(token) > 2
    }


def _token_overlap(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / max(1, len(left))


def _clean_fact_text(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("**", " ")).strip()


def _join_paragraphs(paragraphs: Sequence[str]) -> str:
    return "\n\n".join(paragraph.strip() for paragraph in paragraphs if paragraph.strip())


def _pick_story(outline: Dict[str, object]) -> Dict[str, object] | None:
    candidates = list(outline.get("story_candidates", []))
    return candidates[0] if candidates else None


def _fact(fact_map: Dict[str, object], key: str, fallback: str = "") -> str:
    return _clean_fact_text(fact_map.get(key, fallback))


def compose_grounded_draft(
    prompt: str,
    outline: Dict[str, object],
    fact_map: Dict[str, object],
) -> str:
    del prompt

    school = _fact(fact_map, "school", "my university")
    major = _fact(fact_map, "major", "my major")
    cs_origin = _fact(fact_map, "cs_origin", "My interest in technology started early and kept growing.")
    tech_interest = _fact(fact_map, "technology_interest")
    goal_focus = _fact(fact_map, "career_goal_focus")
    goal_long = _fact(fact_map, "career_goal_long_term")
    goal_short = _fact(fact_map, "career_goal_short_term")
    service_hours = _fact(fact_map, "community_service_hours")
    fundraising = _fact(fact_map, "fundraising_total")
    moved = _fact(fact_map, "moved_frequently")
    hardship = _fact(fact_map, "financial_hardship")
    leadership_scope = _fact(fact_map, "leadership_budget_scope")
    story = _pick_story(outline)
    story_summary = _clean_fact_text(story.get("story_summary")) if story else ""
    story_beats = list(story.get("story_beats", [])) if story else []
    outcome = _clean_fact_text(story.get("outcome")) if story else ""
    theme = str(outline.get("theme", "general"))

    if theme == "why_cs":
        return _join_paragraphs(
            [
                " ".join(part for part in [
                    "I am pursuing computer science because my curiosity about technology became a serious long-term commitment.",
                    cs_origin,
                    tech_interest,
                ] if part),
                " ".join(part for part in [
                    f"At {school}, I now study {major}.",
                    goal_focus,
                    story_summary,
                ] if part),
                " ".join(part for part in [
                    goal_short,
                    goal_long,
                    "That combination of curiosity, technical training, and long-term purpose is what keeps me invested in this path.",
                ] if part),
            ]
        )

    if theme == "community_impact":
        return _join_paragraphs(
            [
                " ".join(part for part in [
                    "The way I try to make an impact is by taking responsibility for work that helps other people directly.",
                    service_hours,
                    fundraising,
                ] if part),
                " ".join(part for part in [
                    leadership_scope,
                    story_summary,
                    story_beats[0] if story_beats else "",
                ] if part),
                " ".join(part for part in [
                    f"That same mindset carries into my work as a {major} student at {school}.",
                    goal_long,
                    outcome,
                ] if part),
            ]
        )

    if theme == "educational_barrier":
        return _join_paragraphs(
            [
                " ".join(part for part in [
                    "One of the biggest forces in my growth has been learning how to adapt to change without losing momentum.",
                    moved,
                    "Financial pressure has also made that resilience more practical than abstract." if hardship else "",
                ] if part),
                " ".join(part for part in [
                    story_summary,
                    story_beats[1] if len(story_beats) > 1 else "",
                    outcome,
                ] if part),
                " ".join(part for part in [
                    f"That experience now shapes how I approach school at {school} as a {major} student.",
                    goal_short,
                ] if part),
            ]
        )

    if theme == "leadership":
        return _join_paragraphs(
            [
                " ".join(part for part in [
                    "My strongest skill is practical leadership: staying composed, helping other people operate well, and following through when the work is demanding.",
                    leadership_scope,
                    story_summary,
                ] if part),
                " ".join(part for part in [
                    story_beats[0] if story_beats else "",
                    story_beats[1] if len(story_beats) > 1 else "",
                    service_hours,
                ] if part),
                " ".join(part for part in [
                    f"I bring that same approach into my work at {school} as a {major} student.",
                    goal_long,
                    outcome,
                ] if part),
            ]
        )

    if theme == "creative_side":
        return _join_paragraphs(
            [
                " ".join(part for part in [
                    "I express creativity most often through problem solving, experimentation, and building better systems.",
                    tech_interest,
                    story_summary,
                ] if part),
                " ".join(part for part in [
                    story_beats[0] if story_beats else "",
                    story_beats[2] if len(story_beats) > 2 else "",
                ] if part),
                " ".join(part for part in [
                    f"That creative process is a major reason I enjoy studying {major} at {school}.",
                    goal_focus,
                    outcome,
                ] if part),
            ]
        )

    return _join_paragraphs(
        [
            " ".join(part for part in [story_summary, cs_origin or moved or tech_interest] if part),
            f"I am currently studying {major} at {school}.",
            " ".join(part for part in [goal_focus, goal_short, goal_long] if part),
        ]
    )


def score_source_overlap(draft: str, source_texts: Sequence[str], *, ngram_size: int = 6) -> Dict[str, object]:
    draft_sentences = _normalized_sentences(draft)
    reused_sentences: List[str] = []
    max_ngram_overlap = 0.0

    for source_text in source_texts:
        source_sentences = set(_normalized_sentences(source_text))
        reused_sentences.extend(
            sentence for sentence in draft_sentences
            if len(sentence.split()) >= 8 and sentence in source_sentences
        )
        overlap = _ngram_overlap_ratio(draft, source_text, ngram_size=ngram_size)
        if overlap > max_ngram_overlap:
            max_ngram_overlap = overlap

    reused_sentences = sorted(set(reused_sentences))
    blocked = bool(reused_sentences) or max_ngram_overlap >= 0.35
    return {
        "blocked": blocked,
        "max_ngram_overlap": max_ngram_overlap,
        "reused_sentences": reused_sentences,
    }


def _normalized_sentences(text: str) -> List[str]:
    sentences = []
    for sentence in re.split(r"(?<=[.!?])\s+", _clean_fact_text(text).lower()):
        normalized = re.sub(r"[^a-z0-9' ]+", "", sentence).strip()
        if normalized:
            sentences.append(normalized)
    return sentences


def _ngram_overlap_ratio(left: str, right: str, *, ngram_size: int) -> float:
    left_tokens = re.findall(r"[a-z0-9']+", left.lower())
    right_tokens = re.findall(r"[a-z0-9']+", right.lower())
    left_ngrams = _ngrams(left_tokens, ngram_size)
    right_ngrams = _ngrams(right_tokens, ngram_size)
    if not left_ngrams:
        return 0.0
    return len(left_ngrams & right_ngrams) / len(left_ngrams)


def _ngrams(tokens: Sequence[str], size: int) -> set[tuple[str, ...]]:
    if len(tokens) < size:
        return set()
    return {tuple(tokens[index:index + size]) for index in range(len(tokens) - size + 1)}
