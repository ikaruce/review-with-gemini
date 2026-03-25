#!/usr/bin/env python3
"""Build a Gemini code review prompt from PR metadata and diff."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REVIEW_INSTRUCTIONS = """\
You are an expert code reviewer. Review the following pull request diff carefully.

For each finding, use one of these severity labels:
- CRITICAL: Security vulnerabilities, data loss risks, production outages
- HIGH: Significant bugs, broken error handling, missing auth checks
- MEDIUM: Code quality issues, performance concerns, missing tests
- LOW: Style issues, minor improvements
- NOTE: Observations, suggestions, praise

Format your response EXACTLY as follows:

## Summary
<2-4 sentence overall assessment>

### CRITICAL
<findings or "No critical issues found.">

### HIGH
<findings or "No high severity issues found.">

### MEDIUM
<findings or "No medium severity issues found.">

### LOW
<findings or "No low severity issues found.">

### NOTE
<optional observations>

---
**Verdict:** <one of: ✅ Approved / ⚠️ Approved with suggestions / ❌ Changes requested>
"""

TRUNCATION_NOTICE = (
    "\n\n> ⚠️ **Diff truncated**: The diff exceeded the size limit and was truncated. "
    "Some files may not have been reviewed.\n"
)


def build_prompt(
    *,
    pr_title: str,
    pr_body: str,
    base_ref: str,
    head_ref: str,
    diff_content: str,
    extra_instructions: str = "",
    max_diff_bytes: int = 80_000,
) -> tuple[str, bool]:
    """Build a Gemini review prompt.

    Returns:
        (prompt_text, was_truncated)
    """
    encoded = diff_content.encode("utf-8")
    was_truncated = len(encoded) > max_diff_bytes
    if was_truncated:
        diff_content = encoded[:max_diff_bytes].decode("utf-8", errors="replace")
        diff_content += TRUNCATION_NOTICE

    instructions = REVIEW_INSTRUCTIONS
    if extra_instructions.strip():
        instructions += f"\nAdditional instructions:\n{extra_instructions.strip()}\n"

    prompt = f"""{instructions}
---

## Pull Request: {pr_title}

**Branch:** `{head_ref}` → `{base_ref}`

**Description:**
{pr_body or "_No description provided._"}

---

## Diff

```diff
{diff_content}
```
"""
    return prompt, was_truncated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Gemini code review prompt")
    parser.add_argument("--pr-title", required=True)
    parser.add_argument("--pr-body", default="")
    parser.add_argument("--base-ref", required=True)
    parser.add_argument("--head-ref", required=True)
    parser.add_argument("--diff-file", required=True, type=Path)
    parser.add_argument("--instructions", default="")
    parser.add_argument("--max-diff-bytes", type=int, default=80_000)
    parser.add_argument("--output-file", type=Path, default=None)
    args = parser.parse_args(argv)

    if not args.diff_file.exists():
        print(f"Error: diff file not found: {args.diff_file}", file=sys.stderr)
        return 1

    diff_content = args.diff_file.read_text(encoding="utf-8", errors="replace")
    prompt, was_truncated = build_prompt(
        pr_title=args.pr_title,
        pr_body=args.pr_body,
        base_ref=args.base_ref,
        head_ref=args.head_ref,
        diff_content=diff_content,
        extra_instructions=args.instructions,
        max_diff_bytes=args.max_diff_bytes,
    )

    if was_truncated:
        print("::warning::Diff was truncated to fit within size limit.", file=sys.stderr)

    if args.output_file:
        args.output_file.write_text(prompt, encoding="utf-8")
    else:
        print(prompt, end="")

    return 0


if __name__ == "__main__":
    sys.exit(main())
