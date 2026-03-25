#!/usr/bin/env python3
"""Append bot marker, truncate if needed, and post a comment to a PR."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

BOT_MARKER = "<!-- gemini-review -->"
MAX_COMMENT_CHARS = 60_000
TRUNCATION_FOOTER = (
    "\n\n> ⚠️ **Response truncated** due to GitHub comment size limits. "
    "See the [Actions log]({run_url}) for the full output."
)


def prepare_comment(
    review_text: str,
    marker: str = BOT_MARKER,
    max_chars: int = MAX_COMMENT_CHARS,
    run_url: str = "",
) -> str:
    """Append marker and truncate to GitHub comment character limit.

    Returns a new string — never mutates the input.
    """
    full_text = f"{review_text}\n{marker}"
    if len(full_text) <= max_chars:
        return full_text

    footer = TRUNCATION_FOOTER.format(run_url=run_url) + f"\n{marker}"
    truncated_body = full_text[: max_chars - len(footer)]
    return truncated_body + footer


def post_comment(
    pr_number: str,
    comment_text: str,
    repo: str | None = None,
) -> int:
    """Post comment to PR via gh CLI. Returns exit code."""
    resolved_repo = repo or os.environ.get("GITHUB_REPOSITORY", "")
    cmd = ["gh", "pr", "comment", pr_number, "--body", comment_text]
    if resolved_repo:
        cmd.extend(["--repo", resolved_repo])

    result = subprocess.run(cmd, check=False)
    return result.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Post Gemini review comment to PR")
    parser.add_argument("--pr-number", required=True)
    parser.add_argument("--review-file", required=True, type=Path)
    parser.add_argument("--marker", default=BOT_MARKER)
    parser.add_argument("--max-chars", type=int, default=MAX_COMMENT_CHARS)
    parser.add_argument("--repo", default=None)
    args = parser.parse_args(argv)

    if not args.review_file.exists():
        print(f"Error: review file not found: {args.review_file}", file=sys.stderr)
        return 1

    run_url = (
        f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/"
        f"{os.environ.get('GITHUB_REPOSITORY', '')}/"
        f"actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    )

    review_text = args.review_file.read_text(encoding="utf-8")
    comment_text = prepare_comment(
        review_text,
        marker=args.marker,
        max_chars=args.max_chars,
        run_url=run_url,
    )

    return post_comment(args.pr_number, comment_text, repo=args.repo)


if __name__ == "__main__":
    sys.exit(main())
