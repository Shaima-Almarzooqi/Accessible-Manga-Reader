"""Character notes: the lines about people that a model writes and reads."""

import re

from .people import find_character, is_proper_name, set_character
from .store import Series, blank_series
from .titles import slug

# The prompt asks for "Name, looks, role". Models and readers also write the others.
_LINES_WITH_A_COLON = (
    re.compile(r"[-*•]\s*([^:]{1,60}?)\s*:\s*(.*)"),
    re.compile(r"([^:,]{1,60}?)\s*:\s*(.+)"),
)
_LINE_WITH_A_COMMA = re.compile(r"([^:,]{1,40}?)\s*,\s*(.+)")

# "She turns away, and the room goes quiet" has the shape of "Name, looks, role" too.
# These words give an English sentence away. In another language a stray sentence
# may come through; it is rare in a list, and the reader sees the bank.
_STARTS_A_SENTENCE = re.compile(
    r"i|he|she|it|we|they|you|this|that|there|here|after|when|before|if|as|once|meanwhile"
)
_STARTS_A_CLAUSE = re.compile(r"and|but|or|so|then|while|although|because|which|who|that")

# A request carries the notes, so they cannot grow without end.
MAX_RESTORED_CHARACTERS = 24


def notes_from_text(text: str) -> list[tuple[str, str]]:
    """The people in a block of notes, as (name, description)."""
    found = []
    for line in map(str.strip, text.split("\n")):
        if line.upper().startswith("LABELS"):
            continue
        match = next(filter(None, (shape.fullmatch(line) for shape in _LINES_WITH_A_COLON)), None)
        if not match:
            match = _LINE_WITH_A_COMMA.fullmatch(line)
            if not match or not _is_about_a_person(match[1], match[2]):
                continue
        name = match[1].strip()
        is_a_heading = name.isupper() and len(name.split()) > 4
        if name and not is_a_heading:
            found.append((name, match[2].strip()))
    return found


def _is_about_a_person(name: str, rest: str) -> bool:
    """Whether a line with a comma is a name with what there is to say, or a sentence."""
    words, more = name.split(), rest.split()
    if not 1 <= len(words) <= 4 or len(more) < 2 or re.search(r"[.!?;]", name):
        return False
    first, second = (word.strip(",.\"'").lower() for word in (words[0], more[0]))
    return not (_STARTS_A_SENTENCE.fullmatch(first) or _STARTS_A_CLAUSE.fullmatch(second))


def names_in_notes(text: str) -> list[str]:
    return [name for name, _description in notes_from_text(text)]


def notes_with_dropped_characters(previous: str, fresh: str) -> str:
    """The notes a model just wrote, with the people it left out put back.

    It writes them anew every time, in under 200 words, so when the cast grows
    somebody from the beginning is dropped and would be a stranger from then on.

    Somebody without a name stays away when a new name appears: "the man in the hat"
    is gone because he turned out to be Rick, and would be there twice.
    """
    if not previous.strip() or not fresh.strip():
        return fresh if fresh.strip() else previous
    earlier = {slug(name) for name in names_in_notes(previous)}
    known = {slug(name) for name in names_in_notes(fresh)}
    a_name_came_out = any(
        is_proper_name(name) and slug(name) not in earlier for name in names_in_notes(fresh)
    )
    dropped: dict[str, str] = {}
    for name, description in notes_from_text(previous):
        if slug(name) not in known and (is_proper_name(name) or not a_name_came_out):
            dropped.setdefault(slug(name), f"{name}, {description}" if description else name)
    lines = list(dropped.values())[:MAX_RESTORED_CHARACTERS]
    return "\n".join([fresh.rstrip(), *lines]) if lines else fresh


def merge_notes(record: Series, text: str) -> list[str]:
    """Add a book's notes to the bank of its series. Returns the names that are new to it."""
    added = []
    for name, description in notes_from_text(text):
        if not find_character(record, name):
            added.append(name)
        set_character(record, name, description)
    return added


def notes_text(record: Series) -> str:
    """Everybody in a bank, as notes."""
    return "\n".join(
        f"- {character['name']}: {character['description']}"
        if character["description"]
        else f"- {character['name']}"
        for character in record["characters"]
    )


def notes_for_book(record: Series, book_notes: str) -> str:
    """The notes to send: the cast of the series, with what this book says about it on top."""
    together = blank_series(record["name"])
    merge_notes(together, notes_text(record))
    merge_notes(together, book_notes)
    return notes_text(together)
