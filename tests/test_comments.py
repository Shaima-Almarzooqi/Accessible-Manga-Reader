"""Code says what it does and why. What was measured, and when, is in quality/README.md."""

import re
from pathlib import Path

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


def test_no_results_of_measuring_stand_in_the_code() -> None:
    found = [
        f"{file.relative_to(ROOT)}: {match[0]}"
        for file in FILES
        if file.name != Path(__file__).name
        for pattern in (A_DATE, A_SCORE)
        if (match := pattern.search(file.read_text(encoding="utf-8")))
    ]
    assert found == []
