"""Reads a model's answer: the script of each page, and the panels in a script."""

import json
import re
from typing import Any

from core import data

from .labels import FALLBACK, apply_labels, clean_character_notes, labels_from_notes

_PAGE = re.compile(r"^===\s*PAGE\s+(\d+)\s*===\s*$", re.MULTILINE)
_NOTES = re.compile(r"^===\s*CHARACTER NOTES\s*===\s*$", re.MULTILINE)
# "Panel 2 (top left): ", the place being optional in scripts of older versions.
_PANEL = re.compile(r"^Panel\s+\d+\s*(?:\(([^)\n]*)\))?\s*:\s*", re.MULTILINE)

# After a sentence, who says or thinks something: Ann: "..." or Ann (thinking): ... A word in
# a name has no full stop after it, but for a title or an initial. The same tells that nothing
# ends there: "Mr. Smith" is one name.
_TITLE = rf"(?:(?:[^\W\d_]|{'|'.join(data.load('titles')['titles'])})\.)+"
_WORD = rf"(?:{_TITLE}|[^\s:\"“]*[^\s:\"“.!?…])"
_SOMEBODY = re.compile(
    r"(?P<before>\S{0,20}[.!?…\"”»」)])[ \t]+"
    rf"(?P<who>(?=[^\W\d_])(?:{_WORD} ){{0,5}}?[^\s:\"“]+"
    r"(?: \([^)\n]{1,30}\):|:(?= ?[\"“«「])))",
    re.IGNORECASE,
)
_ONLY_A_TITLE = re.compile(_TITLE, re.IGNORECASE)

_JSON = json.JSONDecoder()

# Characters: a sentence or two, the reader is listening.
_ENOUGH = 200


class NoScriptError(ValueError):
    """The model answered with something else than a script, such as that it sees no picture."""

    def __init__(self, answer: str) -> None:
        super().__init__("no page headers in the answer")
        self.answer = answer

    @property
    def start(self) -> str:
        """The first words of the answer, for the reader to hear what went wrong."""
        said = " ".join(self.answer.split())
        return said if len(said) <= _ENOUGH else said[:_ENOUGH].rsplit(" ", 1)[0] + "..."


def parse_response(text: str, previous_notes: str = "") -> tuple[dict[int, str], str]:
    """The script of each page, and the character notes ("" when there are none).

    previous_notes gives the words for the labels when this answer reports none,
    so they stay the same through a book.

    Raises NoScriptError when there is no page in the answer at all.
    """
    body, _header, notes = _partition(_NOTES, text)
    notes = clean_character_notes(notes.strip())
    pages = list(_PAGE.finditer(body))
    if not pages:
        raise NoScriptError(text)
    labels = labels_from_notes(notes) or labels_from_notes(previous_notes) or FALLBACK
    ends = [page.start() for page in pages[1:]] + [len(body)]
    return {
        int(page[1]): apply_labels(_a_line_each(body[page.end() : end].strip()), labels)
        for page, end in zip(pages, ends, strict=True)
    }, notes


def _a_line_each(script: str) -> str:
    """Give what is said a line of its own, on a page where nothing has. Elsewhere such words
    are in a description or in somebody's mouth."""
    lines = [line for line in script.splitlines() if line.strip()]
    if not all(_PANEL.match(line) for line in lines):
        return script

    def apart(found: re.Match[str]) -> str:
        if _ONLY_A_TITLE.fullmatch(found["before"]):
            return found[0]
        return f"{found['before']}\n{found['who']}"

    return _SOMEBODY.sub(apart, script)


def read_list(answer: str) -> list[Any] | None:
    """The last JSON list in an answer, or None when there is none. Models put talk around it,
    and sometimes a draft before it. What is in it can be anything."""
    found, place = None, 0
    while (start := answer.find("[", place)) >= 0:
        try:
            found, place = _JSON.raw_decode(answer, start)
        except ValueError:
            place = start + 1
    return found


def _partition(pattern: re.Pattern[str], text: str) -> tuple[str, str, str]:
    match = pattern.search(text)
    return (text[: match.start()], match[0], text[match.end() :]) if match else (text, "", "")


def split_panels(script: str) -> list[str]:
    """One piece per panel: its line and everything up to the next.

    Text before the first panel joins it, and a script without panels is one piece.
    """
    script = script.strip()
    starts = [match.start() for match in _PANEL.finditer(script)]
    if not starts:
        return [script] if script else []
    ends = [*starts[1:], len(script)]
    panels = [script[start:end].strip() for start, end in zip(starts, ends, strict=True)]
    if before := script[: starts[0]].strip():
        panels[0] = f"{before}\n{panels[0]}"
    return panels


def panel_position(panel: str) -> str:
    """Where a panel is on the page, such as "top right". Older scripts do not say."""
    match = _PANEL.match(panel.lstrip())
    return (match[1] or "").strip() if match else ""


def strip_panel_labels(text: str) -> str:
    """The text without "Panel 2 (top left):", so it reads as a continuous story."""
    return _PANEL.sub("", text)
