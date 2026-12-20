"""What the list of books says about a book: all a reader hears while going through it."""

from core.texts import tr

from .book import Book


def status_text(book: Book, processing: bool = False) -> str:
    """The mark of the reader first, to hear it without waiting for the numbers."""
    wanted = len(book.wanted_pages)
    if not book.page_count:
        status = tr("library-no-pages")
    elif not book.is_complete():
        status = tr(
            "library-pages-processed",
            processed_count=book.processed_count(),
            page_count=wanted,
        )
    elif book.finished:
        status = tr("library-pages", page_count=wanted)
    else:
        status = tr("library-ready-read-pages", page_count=wanted)
    if book.left_out:
        status = tr("library-status-left-out", status=status, left_out=len(book.left_out))
    if processing:
        status = tr("library-status-busy", status=status)
    return tr("library-status-finished", status=status) if book.finished else status
