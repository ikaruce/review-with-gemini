"""Unit tests for find_parent_comment.py"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / ".github" / "actions" / "_scripts"))

from find_parent_comment import BOT_LOGIN, BOT_MARKER, fetch_pr_comments, find_parent_comment, main


class TestFindParentComment:
    def test_finds_most_recent_bot_comment(self, sample_comments: list[dict]) -> None:
        # Comment 1003 is the human reply; parent should be 1002 (most recent bot before 1003)
        result = find_parent_comment(sample_comments, current_comment_id=1003)
        assert result is not None
        assert result["id"] == 1002

    def test_returns_none_when_no_bot_comment(self, sample_comments: list[dict]) -> None:
        # Use comment ID 1001 — no bot comment exists before it
        result = find_parent_comment(sample_comments, current_comment_id=1001)
        assert result is None

    def test_returns_none_when_no_marker(self) -> None:
        comments = [
            {
                "id": 10,
                "user": {"login": BOT_LOGIN, "type": "Bot"},
                "body": "Bot comment without marker",
            },
            {
                "id": 20,
                "user": {"login": "alice", "type": "User"},
                "body": "Reply",
            },
        ]
        result = find_parent_comment(comments, current_comment_id=20)
        assert result is None

    def test_ignores_bot_comments_after_current(self, sample_comments: list[dict]) -> None:
        # Comment 1003 is human; bot comment 1004 is AFTER it — should not be returned
        result = find_parent_comment(sample_comments, current_comment_id=1003)
        assert result is not None
        assert result["id"] != 1004

    def test_picks_most_recent_when_multiple_candidates(self) -> None:
        comments = [
            {
                "id": 100,
                "user": {"login": BOT_LOGIN, "type": "Bot"},
                "body": f"First review\n{BOT_MARKER}",
            },
            {
                "id": 200,
                "user": {"login": BOT_LOGIN, "type": "Bot"},
                "body": f"Second review\n{BOT_MARKER}",
            },
            {
                "id": 300,
                "user": {"login": "alice", "type": "User"},
                "body": "Human reply",
            },
        ]
        result = find_parent_comment(comments, current_comment_id=300)
        assert result is not None
        assert result["id"] == 200  # Most recent bot comment

    def test_ignores_non_bot_users(self) -> None:
        comments = [
            {
                "id": 10,
                "user": {"login": "alice", "type": "User"},
                "body": f"Human comment with marker {BOT_MARKER}",
            },
            {
                "id": 20,
                "user": {"login": "bob", "type": "User"},
                "body": "Bob reply",
            },
        ]
        result = find_parent_comment(comments, current_comment_id=20)
        assert result is None

    def test_custom_bot_login(self) -> None:
        comments = [
            {
                "id": 10,
                "user": {"login": "my-custom-bot[bot]", "type": "Bot"},
                "body": f"Custom bot review\n{BOT_MARKER}",
            },
            {
                "id": 20,
                "user": {"login": "alice", "type": "User"},
                "body": "Reply",
            },
        ]
        result = find_parent_comment(
            comments, current_comment_id=20, bot_login="my-custom-bot[bot]"
        )
        assert result is not None
        assert result["id"] == 10

    def test_does_not_mutate_input_list(self, sample_comments: list[dict]) -> None:
        original_length = len(sample_comments)
        find_parent_comment(sample_comments, current_comment_id=1003)
        assert len(sample_comments) == original_length


class TestFetchPrComments:
    def test_calls_gh_api(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import json
        from unittest.mock import MagicMock, patch

        monkeypatch.setenv("GITHUB_REPOSITORY", "org/repo")
        fake_comments = [{"id": 1, "user": {"login": "alice"}, "body": "hi"}]
        with patch("find_parent_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps(fake_comments),
            )
            result = fetch_pr_comments("42")
            assert result == fake_comments
            cmd = mock_run.call_args[0][0]
            assert "gh" in cmd
            assert "repos/org/repo/issues/42/comments" in " ".join(cmd)

    def test_raises_on_gh_failure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from unittest.mock import MagicMock, patch

        monkeypatch.setenv("GITHUB_REPOSITORY", "org/repo")
        with patch("find_parent_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stderr="not found")
            with pytest.raises(RuntimeError, match="gh api failed"):
                fetch_pr_comments("999")

    def test_uses_explicit_repo_arg(self) -> None:
        import json
        from unittest.mock import MagicMock, patch

        with patch("find_parent_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="[]")
            fetch_pr_comments("1", repo="explicit/repo")
            cmd = mock_run.call_args[0][0]
            assert "repos/explicit/repo/issues/1/comments" in " ".join(cmd)


class TestFindParentCommentCLI:
    def test_writes_parent_body_to_file(self, tmp_path: Path, sample_comments: list[dict]) -> None:
        import json
        from unittest.mock import MagicMock, patch

        output_file = tmp_path / "parent.txt"
        with patch("find_parent_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps(sample_comments),
            )
            exit_code = main([
                "--pr-number", "42",
                "--comment-id", "1003",
                "--output-file", str(output_file),
            ])
        assert exit_code == 0
        assert output_file.exists()
        assert "gemini-review" in output_file.read_text(encoding="utf-8")

    def test_returns_1_when_no_parent_found(self, tmp_path: Path, sample_comments: list[dict]) -> None:
        import json
        from unittest.mock import MagicMock, patch

        with patch("find_parent_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=json.dumps(sample_comments),
            )
            # Comment 1001 has no bot parent before it
            exit_code = main(["--pr-number", "42", "--comment-id", "1001"])
        assert exit_code == 1

    def test_returns_1_on_api_error(self) -> None:
        from unittest.mock import MagicMock, patch

        with patch("find_parent_comment.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stderr="api error")
            exit_code = main(["--pr-number", "42", "--comment-id", "999"])
        assert exit_code == 1
