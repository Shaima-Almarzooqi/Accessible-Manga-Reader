"""The menus of the reading window."""

from typing import TYPE_CHECKING

import wx

from core.texts import tr
from gui.commands import LINE, Command, Entry, Submenu

if TYPE_CHECKING:
    from .window import ReaderFrame


def navigate_menu(window: "ReaderFrame") -> list[Entry]:
    pages = window.pages
    return [
        Command(tr("reader-next"), pages.next, "Ctrl+PageDown"),
        Command(tr("reader-previous"), pages.previous, "Ctrl+PageUp"),
        # Not Ctrl+Home and Ctrl+End: those go to the ends of the text, as everywhere.
        Command(tr("reader-first-page"), pages.first, "Alt+F"),
        Command(tr("reader-last-page"), pages.last, "Alt+L"),
        Command(tr("reader-go-page"), pages.go_to, "Ctrl+G"),
        Command(tr("reader-find"), pages.find, "Ctrl+F"),
    ]


def view_menu(window: "ReaderFrame") -> list[Entry]:
    pages, work = window.pages, window.work

    def view(mode: str, label: str) -> Command:
        return Command(
            label,
            lambda: pages.show_as(mode),
            kind=wx.ITEM_RADIO,
            ticked=lambda: pages.mode == mode,
        )

    return [
        view("book", tr("reader-entire-book")),
        view("page", tr("reader-page-at-time")),
        view("panel", tr("reader-panel-at-time")),
        LINE,
        Command(
            tr("reader-show-panel-labels"),
            pages.toggle_labels,
            "Ctrl+L",
            tr("reader-show-panel-n-position"),
            kind=wx.ITEM_CHECK,
            ticked=lambda: pages.labels,
            enabled=pages.can_have_labels,
        ),
        Command(
            tr("reader-ask-about-page"), work.ask, "Ctrl+Q", tr("reader-ask-ai-question-about")
        ),
        Command(
            tr("reader-open-html-view"),
            work.show_html,
            "Ctrl+H",
            tr("reader-open-book-html-window"),
        ),
    ]


def book_menu(window: "ReaderFrame") -> list[Entry]:
    work = window.work
    more = Command(
        tr("reader-import-more-pages"), work.add_pages, "Ctrl+I", tr("reader-add-more-image-files")
    )
    return [
        Command(
            tr("reader-reprocess-pages"),
            work.reprocess,
            "Ctrl+R",
            tr("reader-send-page-range-pages"),
        ),
        *([more] if window.book.source_kind == "images" else []),
        LINE,
        Submenu(
            tr("reader-export-button"), work.export_menu, tr("reader-save-book-another-format")
        ),
        Command(tr("reader-close-reader"), window.Close, "Escape"),
    ]
