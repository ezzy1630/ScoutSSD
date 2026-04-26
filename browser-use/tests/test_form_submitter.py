import pytest
from unittest.mock import patch, MagicMock
from form_submitter import _build_submission_prompt, browser_use_submit


def test_build_submission_prompt_contains_url():
    prompt = _build_submission_prompt(
        url="https://apply.example.com",
        scholarship={"title": "Test Scholarship"},
        prep={"essay_text": "My essay"},
        personal_info={"name": "John"},
        essay_text="My essay",
    )
    assert "https://apply.example.com" in prompt
    assert "Test Scholarship" in prompt


def test_build_submission_prompt_contains_essay():
    prompt = _build_submission_prompt(
        url="https://apply.example.com",
        scholarship={"title": "Test"},
        prep={},
        personal_info={},
        essay_text="This is my personal statement",
    )
    assert "This is my personal statement" in prompt


@pytest.mark.asyncio
async def test_browser_use_submit_no_url():
    result = await browser_use_submit("test-id", {"title": "Test"})
    assert result["success"] is False
    assert "No application URL" in result["details"]