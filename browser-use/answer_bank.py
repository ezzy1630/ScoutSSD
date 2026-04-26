from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, List


THEME_MAP = {
    "why are you interested in the major": "why_cs",
    "what have you done to make your school or your community a better place": "community_impact",
    "describe how you have taken advantage of a significant educational opportunity": "educational_barrier",
    "common app personal essay": "personal_story",
    "every person has a creative side": "creative_side",
    "what would you say is your greatest talent": "leadership",
}


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


def _classify_theme(path: Path, text: str) -> str:
    lowered_name = path.stem.lower()
    for marker, theme in THEME_MAP.items():
        if marker in lowered_name:
            return theme
    lowered_text = text.lower()
    if "computer science" in lowered_text or "coding" in lowered_text:
        return "why_cs"
    if "community" in lowered_text or "volunteer" in lowered_text:
        return "community_impact"
    return "general"


def _build_excerpt(text: str) -> str:
    collapsed = " ".join(line.strip() for line in text.splitlines() if line.strip())
    sentences = re.split(r"(?<=[.!?])\s+", collapsed)
    selected: List[str] = []
    total_length = 0
    for sentence in sentences:
        cleaned = sentence.strip()
        if not cleaned:
            continue
        if selected and total_length + len(cleaned) > 900:
            break
        selected.append(cleaned)
        total_length += len(cleaned) + 1
        if len(selected) >= 6:
            break
    return " ".join(selected)


def _derive_style_notes(text: str) -> List[str]:
    cleaned = _clean_text(text)
    sentences = [sentence for sentence in re.split(r"(?<=[.!?])\s+", cleaned) if sentence.strip()]
    notes: List[str] = ["first_person"]
    if '"' in text or "“" in text:
        notes.append("dialogue_opening")
    if any(word in cleaned.lower() for word in {"heat", "shadow", "breeze", "buzzing", "packed boxes"}):
        notes.append("sensory_detail")
    if sentences:
        avg_words = sum(len(sentence.split()) for sentence in sentences) / len(sentences)
        notes.append("short_sentence_mix" if avg_words < 18 else "medium_sentence_mix")
    if any(word in cleaned.lower() for word in {"realize", "learned", "understand", "prepared me"}):
        notes.append("reflective_turn")
    return notes


def _story_blueprint(theme: str, lowered: str) -> tuple[str, List[str], str]:
    if theme == "why_cs":
        return (
            "Early curiosity about computers grew into a serious commitment to study computer science and AI.",
            [
                "Became interested in computers and technology at a young age.",
                "Started learning to code around age eleven and kept building that skill set over time.",
                "Connected computer science with a broader interest in cognition and artificial intelligence.",
            ],
            "That early curiosity turned into a clear academic and long-term career direction.",
        )
    if theme == "community_impact":
        return (
            "Leadership and service work became a way to create tangible impact for other people.",
            [
                "Took on community and leadership responsibilities instead of staying on the sidelines.",
                "Helped organize programs, fundraising, or service efforts with measurable impact.",
                "Carried that service mindset into academic and professional goals.",
            ],
            "The result was a stronger sense of responsibility to build things that help other people.",
        )
    if theme == "educational_barrier":
        return (
            "Persistent adaptation turned uncertainty and change into a source of resilience.",
            [
                "Faced instability or a repeated challenge during formative years.",
                "Learned to adapt quickly instead of avoiding unfamiliar situations.",
                "Used that resilience to keep progressing academically and personally.",
            ],
            "That challenge became evidence that difficult transitions can be turned into growth.",
        )
    if theme == "leadership":
        return (
            "Leadership developed through responsibility, training others, and steady follow-through.",
            [
                "Earned trust in high-responsibility roles by staying calm under pressure.",
                "Helped train or guide other people instead of focusing only on personal performance.",
                "Learned that leadership is operational, not just positional.",
            ],
            "That experience built a practical leadership style centered on execution and service.",
        )
    if theme == "creative_side":
        return (
            "Creativity shows up as problem solving, experimentation, and building better systems.",
            [
                "Approached problems with curiosity rather than routine repetition.",
                "Used technical and analytical interests to explore new ways of solving problems.",
                "Learned to combine structure with experimentation.",
            ],
            "That creative approach now shapes both academic work and future goals.",
        )
    if "moving" in lowered or "move" in lowered:
        return (
            "Repeated moves taught adaptability and the ability to build community quickly.",
            [
                "Moved frequently and had to enter unfamiliar environments more than once.",
                "Learned to initiate connection instead of waiting for certainty.",
                "Turned that adaptability into confidence in new settings.",
            ],
            "The experience reframed change as something manageable rather than threatening.",
        )
    return (
        "A personal experience helped shape academic direction and long-term goals.",
        [
            "Faced a challenge or defining experience during school years.",
            "Learned a durable lesson from that experience.",
            "Applied that lesson to academic and future plans.",
        ],
        "The experience now informs both current work and future ambition.",
    )


def build_answer_bank(essay_dir: Path) -> List[Dict[str, object]]:
    entries: List[Dict[str, object]] = []
    for path in sorted(essay_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        cleaned = _clean_text(text)
        theme = _classify_theme(path, cleaned)
        story_summary, story_beats, outcome = _story_blueprint(theme, cleaned.lower())
        entries.append(
            {
                "theme": theme,
                "source_path": str(path),
                "story_summary": story_summary,
                "story_beats": story_beats,
                "outcome": outcome,
                "facts_used": [theme],
                "style_notes": _derive_style_notes(cleaned),
                "excerpt": _build_excerpt(cleaned),
                "tags": [theme, "essay_source", "story_bank"],
            }
        )
    return entries
