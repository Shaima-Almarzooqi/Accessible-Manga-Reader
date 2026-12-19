"""A book as a list of headings and paragraphs, which every format is made from."""

from collections.abc import Collection
from typing import NamedTuple

from core.library import Book
from core.prompts import panel_position, split_panels, strip_panel_labels
from core.texts import tr


class Item(NamedTuple):
    tag: str  # h1 for the book, h2 for a page, h3 for a panel, p for a line
    text: str


def title_of(book: Book) -> str:
    return book.title or tr("common-book")


def outline(book: Book, labels: bool, pages: Collection[int] | None = None) -> list[Item]:
    """All of it, or only the pages that are named. Those keep their number in the book, so that
    the reader knows where in it they are."""
    items = [Item("h1", title_of(book))]
    for page in book.pages if pages is None else sorted(pages):
        heading = tr("common-page-of", number=page, page_count=book.page_count)
        items.append(Item("h2", heading))
        if script := book.text_of(page):
            items += _page(script, book.shows_labels(labels))
        else:
            items.append(Item("p", tr("common-page-not-processed")))
    return items


def _page(script: str, labels: bool) -> list[Item]:
    if not labels:
        return _lines(script)
    items, panels = [], split_panels(script)
    for number, panel in enumerate(panels, 1):
        heading = tr("common-panel-of", index=number, panels=len(panels))
        position = panel_position(panel)
        items.append(Item("h3", f"{heading} ({position})" if position else heading))
        items += _lines(panel)
    return items


def _lines(script: str) -> list[Item]:
    lines = strip_panel_labels(script).splitlines()
    return [Item("p", line.strip()) for line in lines if line.strip()]
