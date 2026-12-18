"""The list of books. It knows which one the reader means."""

import wx

from core import jobs, library
from core.library import Book
from core.texts import tr
from gui.messages import tell


class BookList(wx.ListBox):
    """Each line is a book and how far it is."""

    def __init__(self, parent: wx.Window) -> None:
        super().__init__(parent, style=wx.LB_EXTENDED)
        self.books: list[Book] = []

    def reload(self, select: Book | None = None) -> None:
        """Read the library from disk again, and select this book or else the first."""
        self.books = library.list_books()
        self.Set([self._line(book) for book in self.books])
        if self.books:
            places = [book.workspace for book in self.books]
            wanted = select.workspace if select else None
            self.SetSelection(places.index(wanted) if wanted in places else 0)

    def _line(self, book: Book) -> str:
        status = library.status_text(book, jobs.registry.is_processing(book))
        return f"{book.title or tr('common-untitled')} ({status})"

    def selected(self) -> list[Book]:
        return [self.books[index] for index in self.GetSelections()]

    def the_one(self) -> Book | None:
        """The selected book. Without one, or with several, the reader hears what to select."""
        chosen = self.selected()
        if len(chosen) == 1:
            return chosen[0]
        tell(
            self.TopLevelParent,
            tr("library-several-items-selected-select")
            if chosen
            else tr("library-select-book-library-first"),
        )
        return None

    def just_above(self) -> Book | None:
        """The book above the selection: where to land when what is selected goes.

        It is never selected itself. None, so the top, when the first book goes.
        """
        first = min(self.GetSelections(), default=0)
        return self.books[first - 1] if first else None

    def select_all(self) -> None:
        for index in range(self.GetCount()):
            self.SetSelection(index)
