#!/usr/bin/env python3
"""Find the most recent Gemini bot comment before a given comment ID."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

BOT_MARKER = "<!-- gemini-review -->"
BOT_LOGIN = "github-actions[bot]"


def fetch_pr_comments(pr_number: str, repo: str | None = None) -> list[dict]:
    """Fetch all issue comments for a PR via gh CLI."""
    resolved_repo = repo or os.environ.get("GITHUB_REPOSITORY", "")
    cmd = [
        "gh", "api",
        f"repos/{resolved_repo}/issues/{pr_number}/comments",
        "--paginate",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"gh api failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def find_parent_comment(
    comments: list[dict],
    current_comment_id: int,
    bot_marker: str = BOT_MARKER,
    bot_login: str = BOT_LOGIN,
) -> dict | None:
    """Return the most recent bot comment with marker posted before current_comment_id.

    Returns a new dict reference — does not mutate the input list.
    """
    candidates = [
        c for c in comments
        if c["user"]["login"] == bot_login
        and bot_marker in c["body"]
        and c["id"] < current_comment_id
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda c: c["id"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find parent Gemini bot comment")
    parser.add_argument("--pr-number", required=True)
    parser.add_argument("--comment-id", required=True, type=int)
    parser.add_argument("--bot-marker", default=BOT_MARKER)
    parser.add_argument("--bot-login", default=BOT_LOGIN)
    parser.add_argument("--repo", default=None)
    parser.add_argument("--output-file", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        comments = fetch_pr_comments(args.pr_number, repo=args.repo)
    except (RuntimeError, json.JSONDecodeError) as exc:
        print(f"Error fetching comments: {exc}", file=sys.stderr)
        return 1

    parent = find_parent_comment(
        comments,
        current_comment_id=args.comment_id,
        bot_marker=args.bot_marker,
        bot_login=args.bot_login,
    )

    if parent is None:
        print("No parent Gemini comment found — skipping reply.", file=sys.stderr)
        return 1  # Signals to caller: no-op

    body = parent["body"]
    if args.output_file:
        args.output_file.write_text(body, encoding="utf-8")
    else:
        print(body, end="")

    return 0


if __name__ == "__main__":
    sys.exit(main())
