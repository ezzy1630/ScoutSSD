from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, Tuple


FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
SECTION_RE = re.compile(r"^##\s+(.+?)\r?\n", re.MULTILINE)


def split_frontmatter(markdown: str) -> Tuple[Dict[str, str], str]:
    match = FRONTMATTER_RE.match(markdown)
    if not match:
        return {}, markdown

    frontmatter_text = match.group(1)
    body = markdown[match.end() :]
    frontmatter: Dict[str, str] = {}
    for raw_line in frontmatter_text.splitlines():
        line = raw_line.strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        frontmatter[key.strip()] = value.strip().strip('"')
    return frontmatter, body


def extract_sections(markdown: str) -> Dict[str, str]:
    sections: Dict[str, str] = {}
    matches = list(SECTION_RE.finditer(markdown))
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
        sections[match.group(1).strip()] = markdown[start:end].strip()
    return sections


def load_profile(path: Path) -> Dict[str, object]:
    text = path.read_text()
    frontmatter, body = split_frontmatter(text)
    sections = extract_sections(body)
    return {
        "path": str(path),
        "text": text,
        "frontmatter": frontmatter,
        "sections": sections,
    }
