#!/usr/bin/env python3
"""Build a Gemini conversational reply prompt."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPLY_INSTRUCTIONS = """\
You are a helpful code review assistant. You previously reviewed a pull request
and a developer has replied to your review with a question or comment.

Guidelines for your response:
- Be concise but thorough
- If they ask for clarification on a specific issue, explain it with examples if helpful
- If they push back on a point, reconsider carefully — acknowledge valid points or
  explain your reasoning politely
- Do NOT repeat the entire original review; focus only on the follow-up discussion
- Keep the same severity labels (CRITICAL/HIGH/etc.) if referencing specific findings
"""


def build_reply_prompt(
    original_review: str,
    human_reply: str,
    extra_instructions: str = "",
) -> str:
    """Build a reply prompt from original review and human reply.

    Returns a new string — does not mutate inputs.
    """
    instructions = REPLY_INSTRUCTIONS
    if extra_instructions.strip():
        instructions += f"\nAdditional instructions:\n{extra_instructions.strip()}\n"

    return f"""{instructions}
---

## Original Review

{original_review.strip()}

---

## Developer's Reply

{human_reply.strip()}

---

Please respond to the developer's reply above.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Gemini reply prompt")
    parser.add_argument("--original-review-file", required=True, type=Path)
    parser.add_argument("--human-reply-file", required=True, type=Path)
    parser.add_argument("--instructions", default="")
    parser.add_argument("--output-file", type=Path, default=None)
    args = parser.parse_args(argv)

    for path in (args.original_review_file, args.human_reply_file):
        if not path.exists():
            print(f"Error: file not found: {path}", file=sys.stderr)
            return 1

    original_review = args.original_review_file.read_text(encoding="utf-8")
    human_reply = args.human_reply_file.read_text(encoding="utf-8")

    prompt = build_reply_prompt(
        original_review=original_review,
        human_reply=human_reply,
        extra_instructions=args.instructions,
    )

    if args.output_file:
        args.output_file.write_text(prompt, encoding="utf-8")
    else:
        print(prompt, end="")

    return 0


if __name__ == "__main__":
    sys.exit(main())
