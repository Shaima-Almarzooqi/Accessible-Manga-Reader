"""Code says what it does and why. What was measured, and when, is in quality/README.md."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
FILES = [
    file
    for folder in ("core", "gui", "data", "quality", "tests")
    for file in (ROOT / folder).rglob("*.*")
    if file.suffix in (".py", ".toml") or file.parent.name == "prompts"
]
A_DATE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
    r" 20\d\d\b"
)
# As in "went wrong in 8 of 8", and not "page 8 of 8".
A_SCORE = re.compile(r"\bin \d+ of (its |the )?\d+\b")


@pytest.mark.parametrize("file", FILES, ids=lambda file: file.relative_to(ROOT).as_posix())
def test_no_results_of_measuring_stand_in_the_code(file: Path) -> None:
    text = file.read_text(encoding="utf-8")
    if file.name == Path(__file__).name:
        return
    assert not A_DATE.search(text)
    assert not A_SCORE.search(text)
