"""The library window, used as a reader does: through its menus, keys and buttons."""

import webbrowser
from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import pytest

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


def titles() -> list[str]:
    return [book.title for book in library.list_books()]


def selected_title(frame: Any) -> str:
    return str(frame.book_list.books[frame.book_list.GetSelections()[0]].title)


def only_book() -> Any:
    (book,) = library.list_books()
    return book
