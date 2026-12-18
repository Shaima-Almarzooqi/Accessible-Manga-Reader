"""Every command of the library, once. The menu bar and the menu of a book both come from here."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import wx

from core import config
from core.library import Book
from core.texts import tr
from gui.export_menu import build_export_menu

from . import about

if TYPE_CHECKING:
    from .window import MainFrame


@dataclass(frozen=True)
class Command:
    """An item of a menu. The menu of one book knows that book, and can fit the item to it."""

    label: str
    run: Callable[[], object]
    keys: str = ""
    explained: str = ""
    id: int = wx.ID_ANY
    ticked: Callable[[Book], bool] | None = None
    # In the menu of one book: another label, and none for what does not belong there.
    for_book: Callable[[Book], str] | None = None
    works_for: Callable[[Book], bool] | None = None


@dataclass(frozen=True)
class Submenu:
    label: str
    build: Callable[[], wx.Menu]
    explained: str = ""


LINE = None
Entry = Command | Submenu | None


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
        Command(
            tr("library-read"),
            reading.read,
            "Alt+R",
            works_for=lambda book: book.processed_count() > 0,
        ),
        Command(tr("library-process-or-resume"), reading.process, "Alt+P", for_book=_process_label),
        Command(
            tr("library-reading-options-book"),
            reading.options,
            "Ctrl+T",
            tr("library-script-style-series-character"),
            for_book=lambda _book: tr("library-reading-options"),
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
        Command(
            tr("library-free-up-space-remove"),
            shelf.free_space,
            explained=tr("library-delete-stored-page-images"),
            for_book=lambda _book: "",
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
            ticked=lambda book: book.finished,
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


class Menus:
    """Makes menus of the commands, and keeps the ticks in the menu bar right."""

    def __init__(self, window: "MainFrame") -> None:
        self.window = window
        self.book = book_menu(window)
        self._ticks: list[tuple[wx.MenuItem, Callable[[Book], bool]]] = []

    def put_bar(self) -> None:
        """Give the window its menu bar."""
        bar = wx.MenuBar()
        for label, entries in (
            (tr("library-file"), file_menu(self.window)),
            (tr("library-book"), self.book),
            (tr("library-help"), help_menu(self.window)),
        ):
            menu = wx.Menu()
            for entry in entries:
                item = self._append(menu, entry)
                if isinstance(entry, Command) and entry.ticked:
                    self._ticks.append((item, entry.ticked))
            bar.Append(menu, label)
        self.window.SetMenuBar(bar)
        self.window.Bind(wx.EVT_MENU_OPEN, self._on_open)

    def for_selection(self) -> wx.Menu | None:
        """The menu for what is selected in the list. No book, no menu."""
        books = self.window.book_list.selected()
        if not books:
            return None
        menu = wx.Menu()
        if len(books) > 1:
            label = tr("library-delete-these-items", selected=len(books))
            self._append(menu, Command(label, self.window.shelf.delete))
            return menu
        for entry in self.book:
            self._append_for(menu, entry, books[0])
        return menu

    def _append_for(self, menu: wx.Menu, entry: Entry, book: Book) -> None:
        if entry is None:
            menu.AppendSeparator()
        elif isinstance(entry, Submenu):
            self._append(menu, replace(entry, explained=""))
        else:
            label = entry.for_book(book) if entry.for_book else entry.label
            if not label:
                return
            item = self._append(menu, replace(entry, label=label, keys="", explained=""))
            if entry.ticked:
                item.Check(entry.ticked(book))
            if entry.works_for:
                item.Enable(entry.works_for(book))

    def _append(self, menu: wx.Menu, entry: Entry) -> wx.MenuItem:
        if entry is None:
            return menu.AppendSeparator()
        if isinstance(entry, Submenu):
            return menu.AppendSubMenu(entry.build(), entry.label, entry.explained)
        label = f"{entry.label}\t{entry.keys}" if entry.keys else entry.label
        # With a tick a screen reader says "checked" or "not checked".
        append = menu.AppendCheckItem if entry.ticked else menu.Append
        item = append(entry.id, label, entry.explained)
        self.window.Bind(wx.EVT_MENU, lambda _event: entry.run(), item)
        return item

    def _on_open(self, event: wx.MenuEvent) -> None:
        """The selection changes without the menu knowing, so ticks are set when it opens."""
        books = self.window.book_list.selected()
        for item, ticked in self._ticks:
            item.Check(len(books) == 1 and ticked(books[0]))
        event.Skip()
