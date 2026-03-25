"""Unit tests for build_prompt.py"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / ".github" / "actions" / "_scripts"))

from build_prompt import TRUNCATION_NOTICE, build_prompt, main


class TestBuildPrompt:
    def test_returns_prompt_and_not_truncated(self, sample_diff: str) -> None:
        prompt, was_truncated = build_prompt(
            pr_title="feat: add login",
            pr_body="Adds login page",
            base_ref="main",
            head_ref="feat/login",
            diff_content=sample_diff,
        )
        assert not was_truncated
        assert "feat: add login" in prompt
        assert "feat/login" in prompt
        assert "main" in prompt

    def test_contains_diff_content(self, sample_diff: str) -> None:
        prompt, _ = build_prompt(
            pr_title="test",
            pr_body="",
            base_ref="main",
            head_ref="feature",
            diff_content=sample_diff,
        )
        assert "src/auth.py" in prompt

    def test_truncates_large_diff(self) -> None:
        large_diff = "+" + "x" * 200_000
        prompt, was_truncated = build_prompt(
            pr_title="big PR",
            pr_body="",
            base_ref="main",
            head_ref="big",
            diff_content=large_diff,
            max_diff_bytes=80_000,
        )
        assert was_truncated
        assert TRUNCATION_NOTICE.strip() in prompt

    def test_no_truncation_when_within_limit(self) -> None:
        small_diff = "+small change"
        _, was_truncated = build_prompt(
            pr_title="small PR",
            pr_body="",
            base_ref="main",
            head_ref="small",
            diff_content=small_diff,
            max_diff_bytes=80_000,
        )
        assert not was_truncated

    def test_extra_instructions_appended(self, sample_diff: str) -> None:
        prompt, _ = build_prompt(
            pr_title="test",
            pr_body="",
            base_ref="main",
            head_ref="feature",
            diff_content=sample_diff,
            extra_instructions="Focus on security only.",
        )
        assert "Focus on security only." in prompt

    def test_empty_instructions_not_appended(self, sample_diff: str) -> None:
        prompt, _ = build_prompt(
            pr_title="test",
            pr_body="",
            base_ref="main",
            head_ref="feature",
            diff_content=sample_diff,
            extra_instructions="   ",
        )
        assert "Additional instructions" not in prompt

    def test_missing_pr_body_uses_placeholder(self, sample_diff: str) -> None:
        prompt, _ = build_prompt(
            pr_title="test",
            pr_body="",
            base_ref="main",
            head_ref="feature",
            diff_content=sample_diff,
        )
        assert "_No description provided._" in prompt

    def test_does_not_mutate_diff_content(self) -> None:
        original_diff = "+hello world"
        diff_copy = original_diff
        build_prompt(
            pr_title="test",
            pr_body="",
            base_ref="main",
            head_ref="feature",
            diff_content=original_diff,
        )
        assert original_diff == diff_copy


class TestBuildPromptCLI:
    def test_outputs_prompt_to_file(self, tmp_diff_file: Path, tmp_path: Path) -> None:
        output_file = tmp_path / "prompt.txt"
        exit_code = main([
            "--pr-title", "feat: login",
            "--pr-body", "Login page",
            "--base-ref", "main",
            "--head-ref", "feature",
            "--diff-file", str(tmp_diff_file),
            "--output-file", str(output_file),
        ])
        assert exit_code == 0
        assert output_file.exists()
        assert "feat: login" in output_file.read_text(encoding="utf-8")

    def test_returns_error_for_missing_diff_file(self, tmp_path: Path) -> None:
        exit_code = main([
            "--pr-title", "test",
            "--pr-body", "",
            "--base-ref", "main",
            "--head-ref", "feature",
            "--diff-file", str(tmp_path / "nonexistent.diff"),
        ])
        assert exit_code == 1
