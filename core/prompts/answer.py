"""Reads a model's answer: the script of each page, and the panels in a script."""

import json
import re
from typing import Any

from .labels import FALLBACK, apply_labels, clean_character_notes, labels_from_notes

_PAGE = re.compile(r"^===\s*PAGE\s+(\d+)\s*===\s*$", re.MULTILINE)
_NOTES = re.compile(r"^===\s*CHARACTER NOTES\s*===\s*$", re.MULTILINE)
# "Panel 2 (top left): ", the place being optional in scripts of older versions.
_PANEL = re.compile(r"^Panel\s+\d+\s*(?:\(([^)\n]*)\))?\s*:\s*", re.MULTILINE)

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
        int(page[1]): apply_labels(body[page.end() : end].strip(), labels)
        for page, end in zip(pages, ends, strict=True)
    }, notes


def read_list(answer: str) -> list[Any]:
    """The JSON list in an answer. It often comes wrapped in talk, which is ignored. Empty when
    there is none; what is in it can be anything."""
    if fenced := re.search(r"```(?:json)?\s*(.+?)```", answer, re.DOTALL):
        answer = fenced[1]
    start, end = answer.find("["), answer.rfind("]")
    try:
        found = json.loads(answer[start : end + 1])
    except ValueError:
        return []
    return found if isinstance(found, list) else []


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
