"""A look at a whole text once it is there, by the model that wrote it.

While it wrote, it saw a few pages at a time. With all of them beside the text it finds what
that could not show: words that went to the wrong person, or somebody who looks different a few
pages on. It answers with words to replace, so a good sentence stays as it is. Of a story
anything can be replaced, of a script by panel only who says a line.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from typing import Any

from core import diagnostics, library, prompts
from core.services.errors import ApiError
from core.texts import tr

# What is checked at once: an issue of a comic, or a chapter of a manga. With its pictures a page
# is about seven images, and Claude takes no more than 600.
_PAGES_AT_ONCE = 24
# In characters. A check mends: an answer that takes away more than this has lost something.
_MOST_TO_LOSE = 300

_QUOTATION = re.compile('[“"„«「『]([^“”"„«»「」『』]+)[”"“»」』]')

# The words that are there, and what comes instead.
Change = tuple[str, str]


def finished_parts(book: library.Book, pages: Iterable[int]) -> list[list[int]]:
    """The parts of a book that these pages are in and that are read from start to end, without
    the pages that were left out."""
    starts = sorted({(page - 1) // _PAGES_AT_ONCE * _PAGES_AT_ONCE for page in pages})
    parts = [
        [page for page in book.wanted_pages if start < page <= start + _PAGES_AT_ONCE]
        for start in starts
    ]
    return [part for part in parts if all(page in book.scripts for page in part)]


def text_of(book: library.Book, part: Sequence[int]) -> str:
    return "\n\n".join(book.scripts[page].strip() for page in part)


def correct(book: library.Book, part: Sequence[int], answer: str) -> int:
    """Make the changes in an answer, and return how many that were.

    ApiError when there is no list of changes in it.
    """
    asked = prompts.read_list(answer)
    if asked is None:
        raise ApiError(tr("reading-check-unreadable"))
    correct_text = _correct_story if book.style == "story" else _correct_speakers
    made = correct_text(book, part, asked)
    diagnostics.write("processing", "text checked", asked=len(asked), made=made)
    return made


def _correct_story(book: library.Book, part: Sequence[int], asked: list[Any]) -> int:
    text = text_of(book, part)
    # Only where the old words are there once: anywhere else it is a guess what was meant.
    clear = [change for change in _usable(asked) if text.count(change[0]) == 1]
    made = 0
    for old, new in _without_losing_words(text, clear):
        for page in part:
            if old in book.scripts[page]:
                book.scripts[page] = book.scripts[page].replace(old, new)
                made += 1
    return made


def _correct_speakers(book: library.Book, part: Sequence[int], asked: list[Any]) -> int:
    """A line that is there once on its page, and only who it is with: the words stay. As the
    page was when it was looked at: two people can be exchanged."""
    made = 0
    before = {page: book.scripts[page].split("\n") for page in part}
    after = {page: list(lines) for page, lines in before.items()}
    for entry in asked:
        match entry:
            case {"page": int(page), "old": str(old), "new": str(new)} if page in before:
                who, _colon, said = new.strip().partition(":")
                same = said.strip() == old.partition(":")[2].strip()
                if who and said and same and old != new and before[page].count(old.strip()) == 1:
                    after[page][before[page].index(old.strip())] = new.strip()
                    made += 1
    for page, lines in after.items():
        book.scripts[page] = "\n".join(lines)
    return made


def _usable(asked: list[Any]) -> Iterator[Change]:
    """Whatever a model writes can be in the list."""
    for entry in asked:
        match entry:
            case {"old": str(old), "new": str(new)} if old.strip() and old != new:
                if len(old) - len(new) <= _MOST_TO_LOSE:
                    yield old, new


def _without_losing_words(text: str, changes: list[Change]) -> list[Change]:
    """Leave out what takes away words that somebody says and brings them back nowhere.

    Nobody who listens can know that something was said. Leaving one out can lose the words of
    another, so it goes on until nothing is lost.
    """
    rest = text
    for old, _new in changes:
        rest = rest.replace(old, "")
    while True:
        back = {word for _old, new in changes for word in _words(new)}
        kept = [
            change
            for change in changes
            if all(
                said in rest or _comes_back(said, back) for said in _QUOTATION.findall(change[0])
            )
        ]
        if len(kept) == len(changes):
            return kept
        changes = kept


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def _comes_back(said: str, back: set[str]) -> bool:
    """Whether the words are in what is new. Most will do: one that was read wrong may change."""
    words = _words(said)
    return len(words - back) <= 0.3 * len(words)
