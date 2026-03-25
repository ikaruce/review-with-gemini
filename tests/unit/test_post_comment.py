"""Unit tests for post_comment.py"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / ".github" / "actions" / "_scripts"))

from post_comment import BOT_MARKER, MAX_COMMENT_CHARS, main, post_comment, prepare_comment


class TestPrepareComment:
    def test_appends_marker(self) -> None:
        result = prepare_comment("Some review text")
        assert result.endswith(BOT_MARKER)

    def test_short_comment_not_truncated(self) -> None:
        text = "Short review."
        result = prepare_comment(text)
        assert text in result
        assert len(result) <= MAX_COMMENT_CHARS

    def test_long_comment_truncated(self) -> None:
        long_text = "x" * 70_000
        result = prepare_comment(long_text, max_chars=MAX_COMMENT_CHARS)
        assert len(result) <= MAX_COMMENT_CHARS
        assert BOT_MARKER in result

    def test_truncated_comment_contains_footer(self) -> None:
        long_text = "x" * 70_000
        result = prepare_comment(long_text, max_chars=MAX_COMMENT_CHARS)
        assert "truncated" in result.lower()

    def test_exact_limit_not_truncated(self) -> None:
        # Build text that with marker fits exactly within limit
        marker_with_newline = f"\n{BOT_MARKER}"
        text = "a" * (100 - len(marker_with_newline))
        result = prepare_comment(text, max_chars=100)
        assert len(result) <= 100
        assert result.endswith(BOT_MARKER)

    def test_custom_marker(self) -> None:
        result = prepare_comment("review", marker="<!-- custom -->")
        assert "<!-- custom -->" in result
        assert BOT_MARKER not in result

    def test_does_not_mutate_input(self) -> None:
        original = "original review text"
        copy = original
        prepare_comment(original)
        assert original == copy

    def test_run_url_in_truncation_footer(self) -> None:
        long_text = "x" * 70_000
        result = prepare_comment(
            long_text,
            max_chars=MAX_COMMENT_CHARS,
            run_url="https://github.com/org/repo/actions/runs/123",
        )
        assert "https://github.com/org/repo/actions/runs/123" in result


class TestPostComment:
    def test_calls_gh_cli_with_correct_args(self) -> None:
        with patch("post_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            result = post_comment("42", "review text", repo="org/repo")
            assert result == 0
            cmd = mock_run.call_args[0][0]
            assert "gh" in cmd
            assert "42" in cmd
            assert "review text" in cmd
            assert "--repo" in cmd
            assert "org/repo" in cmd

    def test_returns_nonzero_on_gh_failure(self) -> None:
        with patch("post_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1)
            result = post_comment("42", "text", repo="org/repo")
            assert result == 1

    def test_uses_github_repository_env_when_no_repo_arg(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GITHUB_REPOSITORY", "myorg/myrepo")
        with patch("post_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            post_comment("1", "text")
            cmd = mock_run.call_args[0][0]
            assert "myorg/myrepo" in cmd


class TestPostCommentCLI:
    def test_posts_review_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        review_file = tmp_path / "review.txt"
        review_file.write_text("## Summary\nLooks good.\n\n**Verdict:** ✅ Approved", encoding="utf-8")
        monkeypatch.setenv("GITHUB_REPOSITORY", "org/repo")
        monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
        monkeypatch.setenv("GITHUB_RUN_ID", "999")
        with patch("post_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            exit_code = main(["--pr-number", "7", "--review-file", str(review_file)])
            assert exit_code == 0
            body_arg = mock_run.call_args[0][0]
            assert BOT_MARKER in " ".join(body_arg)

    def test_returns_error_for_missing_file(self, tmp_path: Path) -> None:
        exit_code = main([
            "--pr-number", "1",
            "--review-file", str(tmp_path / "nonexistent.txt"),
        ])
        assert exit_code == 1
