"""A book as text to go through: whole, a page at a time or a panel at a time."""

import re
from typing import TYPE_CHECKING, NamedTuple

from .prompts import panel_position, split_panels, strip_panel_labels
from .texts import tr

if TYPE_CHECKING:
    from .library import Book


class Place(NamedTuple):
    page: int
    panel: int = 0


def width(text: str) -> int:
    """How many places a text takes in a window. Windows counts a sign such as an emoji as two."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


class View:
    """One way to show a book, as it was when this was made: a model may be reading pages
    again meanwhile.

    after and before give the place to go to from another, or None at that end of the book.
    """

    def __init__(self, book: "Book", labels: bool) -> None:
        self.title = book.title
        self.page_count = book.page_count
        self.labels = labels
        self.is_story = book.style == "story"
        self._scripts = {page: self._script(book, page) for page in book.wanted_pages}

    @staticmethod
    def _script(book: "Book", page: int) -> str:
        if script := book.scripts.get(page):
            return script
        if old := book.text_of(page):
            return f"{tr('common-page-old-text')}\n{old}"
        return tr("common-page-not-processed")

    def header(self, place: Place) -> str:
        """Where the reader is, in words. Nothing when the text itself says so."""
        return ""

    def text(self, place: Place) -> str:
        raise NotImplementedError

    def nearest(self, place: Place) -> Place:
        """This place, or the nearest there is. A book can have lost pages or panels, and a
        reader can have left pages out."""
        return Place(min(self._scripts, key=lambda page: abs(page - place.page), default=1))

    def same_page(self, other: "View", page: int) -> bool:
        return self.labels == other.labels and self._scripts.get(page) == other._scripts.get(page)

    def after(self, place: Place) -> Place | None:
        return next((Place(page) for page in self._scripts if page > place.page), None)

    def before(self, place: Place) -> Place | None:
        return next((Place(page) for page in reversed(self._scripts) if page < place.page), None)

    def _panels(self, page: int) -> list[str]:
        return split_panels(self._scripts[page])

    def _clean(self, text: str) -> str:
        return text if self.labels else strip_panel_labels(text)

    def _page_header(self, page: int) -> str:
        return tr("reader-page", current_page=page, page_count=self.page_count)


class WholeBook(View):
    """One long text. starts has where each page begins in it, counted as a window does.

    A story goes on from page to page without a line in between. It only says where a page
    is that has no new text.
    """

    def __init__(self, book: "Book", labels: bool) -> None:
        super().__init__(book, labels)
        pieces = [f"{self.title}\n"] if self.title else []
        self.starts = {}
        for page, script in self._scripts.items():
            self.starts[page] = sum(width(piece) + 1 for piece in pieces)
            flows = self.is_story and page in book.scripts
            header = "" if flows else f"{self._page_header(page)}\n"
            pieces.append(f"{header}{self._clean(script)}\n")
        self._text = "\n".join(pieces)

    def text(self, place: Place) -> str:
        return self._text

    def page_at(self, offset: int) -> int:
        begun = [page for page, start in self.starts.items() if start <= offset]
        return max(begun) if begun else self.nearest(Place(1)).page  # in the title

    def find(self, wanted: str, after: int) -> tuple[int, int] | None:
        """Where it starts and ends: the next one, or else the first in the book."""
        words = re.compile(re.escape(wanted), re.IGNORECASE)
        before = self._text.encode("utf-16-le", "surrogatepass")[: 2 * after]
        here = len(before.decode("utf-16-le", "surrogatepass"))
        match = words.search(self._text, here + 1) or words.search(self._text)
        if not match:
            return None
        start = width(self._text[: match.start()])
        return start, start + width(match[0])


class PageAtATime(View):
    def header(self, place: Place) -> str:
        return self._page_header(place.page)

    def text(self, place: Place) -> str:
        script = "\n".join(self._panels(place.page))
        return f"{self.header(place)}\n\n{self._clean(script)}"


class PanelAtATime(View):
    def nearest(self, place: Place) -> Place:
        page = super().nearest(place).page
        return Place(page, min(place.panel, len(self._panels(page)) - 1))

    def header(self, place: Place) -> str:
        panels = self._panels(place.page)
        if self.is_story and len(panels) == 1:
            return self._page_header(place.page)
        header = tr(
            "reader-page-panel",
            current_page=place.page,
            page_count=self.page_count,
            current_panel=place.panel + 1,
            panel_count=len(panels),
        )
        position = panel_position(panels[place.panel])
        return f"{header}, {position}" if position else header

    def text(self, place: Place) -> str:
        panel = self._panels(place.page)[place.panel]
        return f"{self.header(place)}\n\n{self._clean(panel)}"

    def after(self, place: Place) -> Place | None:
        if place.panel + 1 < len(self._panels(place.page)):
            return Place(place.page, place.panel + 1)
        return super().after(place)

    def before(self, place: Place) -> Place | None:
        if place.panel:
            return Place(place.page, place.panel - 1)
        if page := super().before(place):
            return Place(page.page, len(self._panels(page.page)) - 1)
        return None


# By the value of the setting reader_view.
VIEWS: dict[str, type[View]] = {"book": WholeBook, "page": PageAtATime, "panel": PanelAtATime}
