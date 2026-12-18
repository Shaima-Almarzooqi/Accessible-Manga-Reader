"""Every command of the library, once. The menu bar and the menu of a book both come from here."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import wx

from core import config
from core.library import Book
from core.texts import tr
from gui.commands import LINE, Command, Entry, Submenu, append
from gui.export_menu import build_export_menu

from . import about

if TYPE_CHECKING:
    from .window import MainFrame


@dataclass(frozen=True)
class BookCommand(Command):
    """Differs in the menu of one book, where that book is known. No label leaves it out there."""

    label_for: Callable[[Book], str] = lambda _book: ""
    works_for: Callable[[Book], bool] = lambda _book: True


def _process_label(book: Book) -> str:
    if book.is_complete():
        return ""
    return tr("library-resume-processing-button" if book.processed_count() else "library-process")


def file_menu(window: "MainFrame") -> list[Entry]:
    importing = window.importing
    return [
        Command(
            tr("library-import-archive-or-pdf"),
            importing.archives,
            "Ctrl+O",
            tr("library-import-cbz-zip-or"),
        ),
        Command(
            tr("library-import-image-files"),
            importing.images,
            "Ctrl+I",
            tr("library-import-batch-image-files"),
        ),
        Command(
            tr("library-import-folder-images"),
            importing.folders,
            "Ctrl+Shift+I",
            tr("library-import-all-images-inside"),
        ),
        LINE,
        Command(tr("library-settings"), window.open_settings, "Alt+S"),
        LINE,
        Command(tr("library-exit"), window.Close, "Alt+F4", id=wx.ID_EXIT),
    ]


def book_menu(window: "MainFrame") -> list[Entry]:
    reading, shelf = window.reading, window.shelf
    return [
        BookCommand(
            tr("library-read"),
            reading.read,
            "Alt+R",
            label_for=lambda _book: tr("library-read"),
            works_for=lambda book: book.processed_count() > 0,
        ),
        BookCommand(
            tr("library-process-or-resume"), reading.process, "Alt+P", label_for=_process_label
        ),
        BookCommand(
            tr("library-reading-options-book"),
            reading.options,
            "Ctrl+T",
            tr("library-script-style-series-character"),
            label_for=lambda _book: tr("library-reading-options"),
        ),
        Command(
            tr("library-character-bank-series"),
            reading.characters,
            explained=tr("library-characters-series-shares-between"),
        ),
        Command(
            tr("library-reprocess-pages"),
            reading.reprocess,
            explained=tr("library-clear-processed-pages-process"),
        ),
        Submenu(
            tr("library-export"),
            lambda: build_export_menu(window, window.book_list.the_one, lambda: window.settings),
            tr("library-save-selected-book-another"),
        ),
        BookCommand(
            tr("library-free-up-space-remove"),
            shelf.free_space,
            explained=tr("library-delete-stored-page-images"),
        ),
        LINE,
        Command(tr("library-move-up"), shelf.move_up, "Ctrl+,", tr("library-move-book-place-up")),
        Command(
            tr("library-move-down"),
            shelf.move_down,
            "Ctrl+.",
            tr("library-move-book-place-down"),
        ),
        LINE,
        Command(
            tr("library-mark-as-finished-reading"),
            shelf.toggle_finished,
            "Ctrl+M",
            tr("library-mark-book-as-you"),
            kind=wx.ITEM_CHECK,
            ticked=lambda: [book.finished for book in window.book_list.selected()] == [True],
        ),
        LINE,
        Command(tr("library-rename"), shelf.rename, "F2"),
        Command(tr("library-delete"), shelf.delete, "Delete"),
    ]


def help_menu(window: "MainFrame") -> list[Entry]:
    return [
        Command(
            tr("library-user-manual"),
            lambda: about.show_manual(window),
            "F1",
            tr("library-step-by-step-guide"),
        ),
        Command(
            tr("library-visit-project-page-on"),
            about.visit_project,
            explained=tr("library-open-projects-page-your"),
        ),
        Command(
            tr("library-report-problem"),
            about.report_problem,
            explained=tr("library-open-page-reporting-issue"),
        ),
        Command(
            tr("library-contact-developer-by-email"),
            lambda: about.show_contact(window),
            explained=tr("library-show-developers-email-address"),
        ),
        LINE,
        Command(
            tr("library-about", app_name=config.APP_NAME),
            lambda: about.show_about(window),
            id=wx.ID_ABOUT,
        ),
    ]


def menu_for(window: "MainFrame", books: list[Book]) -> wx.Menu | None:
    """The menu for the selected books: the Book menu without its keys. No book, no menu."""
    if not books:
        return None
    menu = wx.Menu()
    if len(books) > 1:
        label = tr("library-delete-these-items", selected=len(books))
        append(menu, Command(label, window.shelf.delete), window)
        return menu
    (book,) = books
    for entry in book_menu(window):
        if isinstance(entry, BookCommand):
            if label := entry.label_for(book):
                item = append(menu, Command(label, entry.run), window)
                item.Enable(entry.works_for(book))
        elif isinstance(entry, Command):
            append(menu, replace(entry, keys=""), window)
        else:
            append(menu, entry, window)
    return menu
