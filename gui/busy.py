"""One book is read by a model at a time. What cannot go on meanwhile asks here, and the
reader hears why."""

import wx

from core import jobs
from core.library import Book
from core.texts import tr

from .messages import tell


def this_series(parent: wx.Window | None, name: str) -> bool:
    """True, after saying so, while a book of this series is being read and adds to its bank."""
    reason = jobs.registry.series_reason(name)
    if reason:
        tell(parent, reason, tr("common-processing-in-progress"))
    return bool(reason)


def any_book(parent: wx.Window | None) -> bool:
    """True, after saying so, while a book is being read: another has to wait."""
    reason = jobs.registry.busy_reason()
    if reason:
        tell(parent, reason, tr("common-already-processing"))
    return bool(reason)


def this_book(parent: wx.Window | None, book: Book) -> bool:
    """True, after saying so, while this book is being read and must not change."""
    reason = jobs.registry.blocked_reason(book)
    if reason:
        tell(parent, reason, tr("common-processing-in-progress"))
    return bool(reason)
