"""Compares a script with the lines that are known to be on the page."""

import difflib
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Below this likeness a line of the script is not the line we look for.
SAME_LINE = 0.55
# Above it the words are the same but for punctuation and a stray letter.
WORD_FOR_WORD = 0.97

_SPOKEN = re.compile(r"^[-*• ]*(?P<label>[^:\"“]{1,90}?)\s*:\s*(?P<words>.+)$")
_NOT_SPOKEN = re.compile(r"\W*(panel|===|narrat|text|caption|sfx|sound)", re.IGNORECASE)


@dataclass(frozen=True)
class Line:
    who: str
    text: str


@dataclass(frozen=True)
class Book:
    """A test book: its pages, its people and every line they say or think."""

    title: str
    source: str
    pages: tuple[str, ...]
    note: str
    cast: str
    people: dict[str, re.Pattern[str]]
    misnamed: dict[str, str]
    lines: tuple[Line, ...]


@dataclass
class Score:
    """How the lines of one script fared.

    Every line counts once: right, misnamed, vague, wrong or missing. `words`
    stands apart and counts the lines that were copied word for word.
    """

    right: int = 0
    misnamed: int = 0
    vague: int = 0
    wrong: int = 0
    missing: int = 0
    words: int = 0
    mistakes: list[str] = field(default_factory=list)


def load_book(path: Path) -> Book:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return Book(
        title=data["title"],
        source=data["source"],
        pages=tuple(data["pages"]),
        note=data["note"],
        cast=data["cast"].strip(),
        people={name: re.compile(pattern) for name, pattern in data["people"].items()},
        misnamed=data.get("misnamed", {}),
        lines=tuple(Line(**line) for line in data["lines"]),
    )


def plain(text: str) -> list[str]:
    """The words alone: lettering, dots and dashes differ between good scripts."""
    spaced = re.sub(r"[-–—.…]+", " ", text.lower())  # noqa: RUF001
    return re.sub(r"[^a-z0-9$ ]", "", spaced).split()


def spoken_lines(script: str) -> list[Line]:
    """Every line of the script that puts words in somebody's mouth or head."""
    found = []
    for raw in script.splitlines():
        match = _SPOKEN.match(raw.strip().replace("**", ""))
        if match and not _NOT_SPOKEN.match(match["label"]):
            found.append(Line(match["label"], match["words"]))
    return found


def score(script: str, book: Book) -> Score:
    """Look up each known line in the script and judge the speaker it was given.

    A speaker is right when the label fits that person, by name or by looks,
    misnamed when it is that person under a name that belongs to another,
    wrong when it fits somebody else, and vague when it fits nobody.
    """
    result, left = Score(), spoken_lines(script)
    for line in book.lines:
        wanted = plain(line.text)
        likeness = [
            difflib.SequenceMatcher(None, plain(said.text), wanted).ratio() for said in left
        ]
        best = max(likeness, default=0.0)
        if best < SAME_LINE:
            result.missing += 1
            result.mistakes.append(f"missing: {line.text[:30]}")
            continue
        label = left.pop(likeness.index(best)).who.lower()
        result.words += best >= WORD_FOR_WORD
        fits = [name for name, pattern in book.people.items() if pattern.search(label)]
        if book.misnamed.get(line.who, "\0") in label:
            result.misnamed += 1
            result.mistakes.append(f"misnamed: {line.text[:30]} <- {label}, is {line.who}")
        elif line.who in fits:
            result.right += 1
        elif fits:
            result.wrong += 1
            result.mistakes.append(f"wrong: {line.text[:30]} <- {label}, is {line.who}")
        else:
            result.vague += 1
            result.mistakes.append(f"vague: {line.text[:30]} <- {label}, is {line.who}")
    return result
