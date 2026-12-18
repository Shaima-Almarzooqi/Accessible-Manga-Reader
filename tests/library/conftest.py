"""The library window, used as a reader does: through its menus, keys and buttons."""

import webbrowser
from collections.abc import Callable, Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx

from core import library
from gui.library import MainFrame, reading
from tests.conftest import Keep

OpenApp = Callable[..., Any]


@pytest.fixture
def open_app(keep: Keep) -> OpenApp:
    """The main window, with the books of these titles selected."""

    def start(*selected: str) -> Any:
        frame = keep(MainFrame())
        for index in frame.book_list.GetSelections():
            frame.book_list.Deselect(index)
        for index, book in enumerate(frame.book_list.books):
            if book.title in selected:
                frame.book_list.SetSelection(index)
        return frame

    return start


def items(menu: Any) -> Iterator[Any]:
    for item in menu.GetMenuItems():
        yield item
        if item.GetSubMenu():
            yield from items(item.GetSubMenu())


def items_in_the_bar(frame: Any) -> list[Any]:
    return [item for menu, _title in frame.GetMenuBar().GetMenus() for item in items(menu)]


def command(frame: Any, label: str) -> Any:
    """The item of the menu bar with this label."""
    (item,) = [item for item in items_in_the_bar(frame) if item.GetItemLabelText() == label]
    return item


def choose(frame: Any, label: str) -> None:
    """Choose a command in the menu bar."""
    frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, command(frame, label).GetId()))


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    """The books that processing was started for, with the pages that were chosen."""
    started: list[tuple[str, Any]] = []

    def start(_parent: Any, book: Any, _settings: Any, pages: Any = None, **_rest: Any) -> bool:
        started.append((book.title, pages))
        return True

    monkeypatch.setattr(reading, "start_processing", start)
    return started


@pytest.fixture
def readers(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The books a reader window was opened for."""
    opened: list[str] = []

    def reader(_parent: Any, book: Any, _settings: Any) -> MagicMock:
        opened.append(book.title)
        return MagicMock()

    monkeypatch.setattr(reading, "ReaderFrame", reader)
    return opened


@pytest.fixture
def pages_on_the_web(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    opened: list[str] = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    return opened


def answers_with(monkeypatch: pytest.MonkeyPatch, dialog: str, result: int, **values: Any) -> Any:
    """Replace a dialog of wxWidgets by one that is closed at once with this result."""
    opened = MagicMock()
    opened.ShowModal.return_value = result
    for name, value in values.items():
        getattr(opened, name).return_value = value
    monkeypatch.setattr(wx, dialog, MagicMock(return_value=opened))
    return opened


def titles() -> list[str]:
    return [book.title for book in library.list_books()]


def selected_title(frame: Any) -> str:
    return str(frame.book_list.books[frame.book_list.GetSelections()[0]].title)


def only_book() -> Any:
    (book,) = library.list_books()
    return book
