"""Unit tests for build_reply_prompt.py"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / ".github" / "actions" / "_scripts"))

from build_reply_prompt import build_reply_prompt, main


SAMPLE_REVIEW = """\
## Summary
Critical SQL injection found.

### CRITICAL
- `src/auth.py:9` — SQL injection vulnerability.

**Verdict:** ❌ Changes requested
<!-- gemini-review -->"""

SAMPLE_REPLY = "Can you explain what SQL injection means and how to fix it?"


class TestBuildReplyPrompt:
    def test_contains_original_review(self) -> None:
        prompt = build_reply_prompt(
            original_review=SAMPLE_REVIEW,
            human_reply=SAMPLE_REPLY,
        )
        assert "SQL injection vulnerability" in prompt

    def test_contains_human_reply(self) -> None:
        prompt = build_reply_prompt(
            original_review=SAMPLE_REVIEW,
            human_reply=SAMPLE_REPLY,
        )
        assert SAMPLE_REPLY in prompt

    def test_contains_instructions(self) -> None:
        prompt = build_reply_prompt(
            original_review=SAMPLE_REVIEW,
            human_reply=SAMPLE_REPLY,
        )
        assert "code review assistant" in prompt.lower()

    def test_extra_instructions_appended(self) -> None:
        prompt = build_reply_prompt(
            original_review=SAMPLE_REVIEW,
            human_reply=SAMPLE_REPLY,
            extra_instructions="Always respond in Korean.",
        )
        assert "Always respond in Korean." in prompt

    def test_empty_extra_instructions_not_appended(self) -> None:
        prompt = build_reply_prompt(
            original_review=SAMPLE_REVIEW,
            human_reply=SAMPLE_REPLY,
            extra_instructions="   ",
        )
        assert "Additional instructions" not in prompt

    def test_does_not_mutate_inputs(self) -> None:
        review_copy = SAMPLE_REVIEW
        reply_copy = SAMPLE_REPLY
        build_reply_prompt(original_review=SAMPLE_REVIEW, human_reply=SAMPLE_REPLY)
        assert SAMPLE_REVIEW == review_copy
        assert SAMPLE_REPLY == reply_copy


class TestBuildReplyPromptCLI:
    def test_outputs_to_file(self, tmp_path: Path) -> None:
        review_file = tmp_path / "review.txt"
        reply_file = tmp_path / "reply.txt"
        output_file = tmp_path / "prompt.txt"

        review_file.write_text(SAMPLE_REVIEW, encoding="utf-8")
        reply_file.write_text(SAMPLE_REPLY, encoding="utf-8")

        exit_code = main([
            "--original-review-file", str(review_file),
            "--human-reply-file", str(reply_file),
            "--output-file", str(output_file),
        ])
        assert exit_code == 0
        assert output_file.exists()
        content = output_file.read_text(encoding="utf-8")
        assert "SQL injection" in content
        assert SAMPLE_REPLY in content

    def test_returns_error_for_missing_review_file(self, tmp_path: Path) -> None:
        reply_file = tmp_path / "reply.txt"
        reply_file.write_text(SAMPLE_REPLY, encoding="utf-8")

        exit_code = main([
            "--original-review-file", str(tmp_path / "missing.txt"),
            "--human-reply-file", str(reply_file),
        ])
        assert exit_code == 1

    def test_returns_error_for_missing_reply_file(self, tmp_path: Path) -> None:
        review_file = tmp_path / "review.txt"
        review_file.write_text(SAMPLE_REVIEW, encoding="utf-8")

        exit_code = main([
            "--original-review-file", str(review_file),
            "--human-reply-file", str(tmp_path / "missing.txt"),
        ])
        assert exit_code == 1
