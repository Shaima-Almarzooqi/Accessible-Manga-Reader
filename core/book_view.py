"""A book as text to go through: whole, a page at a time or a panel at a time."""

from typing import TYPE_CHECKING, NamedTuple

from .prompts import panel_position, split_panels, strip_panel_labels
from .texts import tr

if TYPE_CHECKING:
    from .library import Book


class Place(NamedTuple):
    page: int
    panel: int = 0


class View:
    """One way to show a book, as it was when this was made: a model may be reading pages
    again meanwhile.

    after and before give the place to go to from another, or None at that end of the book.
    """

    def __init__(self, book: "Book", labels: bool) -> None:
        self.title = book.title
        self.page_count = book.page_count
        self.labels = labels
        unread = tr("common-page-not-processed")
        self._scripts = {
            page: book.scripts.get(page) or unread for page in range(1, self.page_count + 1)
        }

    def header(self, place: Place) -> str:
        """Where the reader is, in words. Nothing when the text itself says so."""
        return ""

    def text(self, place: Place) -> str:
        raise NotImplementedError

    def after(self, place: Place) -> Place | None:
        return Place(place.page + 1) if place.page < self.page_count else None

    def before(self, place: Place) -> Place | None:
        return Place(place.page - 1) if place.page > 1 else None

    def _panels(self, page: int) -> list[str]:
        return split_panels(self._scripts[page])

    def _clean(self, text: str) -> str:
        return text if self.labels else strip_panel_labels(text)

    def _page_header(self, page: int) -> str:
        return tr("reader-page", current_page=page, page_count=self.page_count)


class WholeBook(View):
    """One long text. starts has where each page begins in it."""

    def __init__(self, book: "Book", labels: bool) -> None:
        super().__init__(book, labels)
        pieces = [f"{self.title}\n"] if self.title else []
        self.starts = {}
        for page, script in self._scripts.items():
            self.starts[page] = sum(len(piece) + 1 for piece in pieces)
            pieces.append(f"{self._page_header(page)}\n{self._clean(script)}\n")
        self._text = "\n".join(pieces)

    def text(self, place: Place) -> str:
        return self._text

    def page_at(self, offset: int) -> int:
        return max((page for page, start in self.starts.items() if start <= offset), default=1)


class PageAtATime(View):
    def header(self, place: Place) -> str:
        return self._page_header(place.page)

    def text(self, place: Place) -> str:
        script = "\n".join(self._panels(place.page))
        return f"{self.header(place)}\n\n{self._clean(script)}"


class PanelAtATime(View):
    def header(self, place: Place) -> str:
        panels = self._panels(place.page)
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
