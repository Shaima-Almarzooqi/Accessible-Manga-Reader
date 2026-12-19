"""The Export menu, the same in the library and in the reader."""

from collections.abc import Callable
from functools import partial

import wx

from core.app_settings import Settings
from core.library import Book
from core.texts import tr
from gui.commands import Command, append
from gui.export_menu import save_book_as_audio

from .saving import FORMATS, save_as


def export_menu(
    window: wx.Window, book: Callable[[], Book | None], settings: Callable[[], Settings]
) -> wx.Menu:
    """book and settings are asked when an item is chosen: in the library another book can be
    selected by then."""

    def with_the_book(save: Callable[[wx.Window, Book, Settings], None]) -> None:
        if chosen := book():
            save(window, chosen, settings())

    commands = [
        Command(
            f"{kind.in_menu}...",
            partial(with_the_book, partial(save_as, ending=ending)),
            kind.keys,
            tr("export-save-book-as", label=kind.label),
        )
        for ending, kind in FORMATS.items()
    ]
    audio = Command(
        tr("export-audio-mp3"),
        partial(with_the_book, save_book_as_audio),
        explained=tr("export-read-book-aloud-save"),
    )
    menu = wx.Menu()
    for command in (*commands, audio):
        append(menu, command, window)
    return menu
