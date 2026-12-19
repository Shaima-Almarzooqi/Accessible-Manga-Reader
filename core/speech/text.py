"""What is read aloud of a book, and cutting it into pieces for a voice."""

import re
from collections.abc import Collection, Iterable, Iterator

from core.exporting.outline import outline
from core.library import Book


def lines_to_read(
    book: Book, labels: bool, pages: Collection[int] | None = None, page_numbers: bool = False
) -> list[str]:
    """Without the pages that were never read by a model, and usually without page numbers: in a
    recording there is nothing to jump to, so they only interrupt."""
    ready = [
        page for page in (book.pages if pages is None else pages) if book.text_of(page).strip()
    ]
    if not ready:
        return []
    return [
        # A heading would otherwise run into the sentence after it.
        f"{text}." if tag != "p" and text[-1] not in ".!?:" else text
        for tag, text in outline(book, labels, ready)
        if page_numbers or tag != "h2"
    ]


def pieces(lines: Iterable[str], limit: int) -> list[str]:
    """Lines together up to so many characters. A line is never cut: the join would be heard."""
    found: list[str] = []
    for line in lines:
        if found and len(found[-1]) + len(line) + 1 < limit:
            found[-1] += f"\n{line}"
        else:
            found.append(line)
    return found


def shortened(line: str, limit: int) -> Iterator[str]:
    """A line in parts that fit, cut between sentences, or else between words, or else anywhere.
    For a voice that leaves out what is too long for it."""
    if len(line) <= limit:
        yield line
        return
    # Chinese and Japanese have no space after a sentence.
    sentences = [part for part in re.split(r"(?<=[.!?。！？])\s*(?=\S)", line) if part]
    if len(sentences) > 1:
        for sentence in sentences:
            yield from shortened(sentence, limit)
        return
    joined = ""
    for word in line.split():
        if joined and len(joined) + len(word) + 1 > limit:
            yield joined
            joined = ""
        joined = f"{joined} {word}" if joined else word
        while len(joined) > limit:
            yield joined[:limit]
            joined = joined[limit:]
    if joined:
        yield joined
