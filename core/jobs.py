"""Which book a model is reading now.

The app stays in use meanwhile, so whatever would disturb the run asks here first. One book
at a time: several would use up a free key in no time, and gain little.
"""

import threading
from typing import TYPE_CHECKING

from .series import same_series
from .texts import tr

if TYPE_CHECKING:
    from .library import Book


class JobRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._book: Book | None = None

    def start(self, book: "Book") -> bool:
        """Claim the one place there is. False when it is taken, also by this same book."""
        with self._lock:
            if self._book is not None:
                return False
            self._book = book
            return True

    def finish(self, book: "Book | None" = None) -> bool:
        """Give the place back. With a book only its own: a late end must not end the next run."""
        with self._lock:
            if book and (self._book is None or self._book.workspace != book.workspace):
                return False
            self._book = None
            return True

    def is_busy(self) -> bool:
        return self._book is not None

    def current_title(self) -> str:
        """The title of the book that is read, or "" without one."""
        book = self._book
        return (book.title or tr("common-book")) if book else ""

    def is_processing(self, book: "Book | None") -> bool:
        current = self._book
        return bool(current and book and current.workspace == book.workspace)

    # Why something has to wait, or None when it does not.

    def busy_reason(self) -> str | None:
        """For starting another run."""
        title = self.current_title()
        return tr("library-still-being-processed-only", title=title) if title else None

    def blocked_reason(self, book: "Book | None") -> str | None:
        """For changing a book."""
        if not self.is_processing(book):
            return None
        return tr("library-being-processed-right-now", title=self.current_title())

    def series_reason(self, name: str) -> str | None:
        """For changing a series. The run has its bank open, and would put the old one back."""
        book = self._book
        if not book or not same_series(book.series, name):
            return None
        return tr("library-series-being-processed", title=self.current_title())


# The one the whole app uses.
registry = JobRegistry()
