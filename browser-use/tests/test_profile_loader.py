from __future__ import annotations


def test_split_frontmatter_crlf():
    from profile_loader import split_frontmatter

    markdown = "---\r\nname: test\r\n---\r\nBody text\r\n"
    frontmatter, body = split_frontmatter(markdown)
    assert frontmatter.get("name") == "test"
    assert "Body text" in body


def test_extract_sections_crlf():
    from profile_loader import extract_sections

    markdown = "## Section One\r\nContent here\r\n## Section Two\r\nMore content\r\n"
    sections = extract_sections(markdown)
    assert "Section One" in sections
    assert "Section Two" in sections
