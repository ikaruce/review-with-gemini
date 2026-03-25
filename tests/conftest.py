"""Shared pytest fixtures for review-with-gemini tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SCRIPTS_DIR = Path(__file__).parent.parent / ".github" / "actions" / "_scripts"


@pytest.fixture
def sample_diff() -> str:
    return (FIXTURES_DIR / "sample.diff").read_text(encoding="utf-8")


@pytest.fixture
def sample_comments() -> list[dict]:
    return json.loads((FIXTURES_DIR / "sample_comments.json").read_text(encoding="utf-8"))


@pytest.fixture
def tmp_diff_file(tmp_path: Path, sample_diff: str) -> Path:
    diff_file = tmp_path / "pr.diff"
    diff_file.write_text(sample_diff, encoding="utf-8")
    return diff_file


@pytest.fixture
def tmp_review_file(tmp_path: Path) -> Path:
    review_file = tmp_path / "review.txt"
    review_file.write_text(
        "## Summary\nLooks good overall.\n\n**Verdict:** ✅ Approved",
        encoding="utf-8",
    )
    return tmp_review_file
