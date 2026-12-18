import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx
from PIL import Image

from core import app_settings, jobs, library
from gui import character_bank, main_frame, reading_options
from gui.settings_dialog import SettingsDialog

from .conftest import Keep, MakeBook, Questions


@pytest.fixture
def open_app(keep: Keep) -> Callable[..., Any]:
    """The main window, with the books of these titles selected."""

    def start(*selected: str) -> Any:
        frame = keep(main_frame.MainFrame())
        for index in frame.book_list.GetSelections():
            frame.book_list.Deselect(index)
        for index, book in enumerate(frame.books):
            if book.title in selected:
                frame.book_list.SetSelection(index)
        return frame

    return start


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The titles of the books that processing was started for."""
    started: list[str] = []

    def start(_parent: Any, book: Any, _settings: Any, **_rest: Any) -> bool:
        started.append(book.title)
        return True

    monkeypatch.setattr(main_frame, "start_processing", start)
    return started


def titles() -> list[str]:
    return [book.title for book in library.list_books()]


def selected_title(frame: Any) -> str:
    return str(frame.books[frame.book_list.GetSelections()[0]].title)


@pytest.mark.parametrize(
    ("removed", "then_on"),
    [(("C",), "B"), (("D",), "C"), (("A",), "B"), (("B", "D"), "A")],
)
def test_removing_books_keeps_your_place(
    open_app: Callable[..., Any],
    make_book: MakeBook,
    questions: Questions,
    removed: tuple[str, ...],
    then_on: str,
) -> None:
    """The selection lands just above what was removed, not back at the top of the library."""
    for title in "ABCD":
        make_book(title)
    frame = open_app(*removed)
    questions.answers = [wx.YES]
    frame.on_delete(None)
    assert titles() == [title for title in "ABCD" if title not in removed]
    assert selected_title(frame) == then_on


def test_removing_asks_first(
    open_app: Callable[..., Any], make_book: MakeBook, questions: Questions
) -> None:
    make_book("A")
    questions.answers = [wx.NO]
    open_app("A").on_delete(None)
    assert titles() == ["A"]
    assert "original file on disk is not affected" in questions.asked[0]


def test_a_new_book_gets_its_reading_options_first(
    open_app: Callable[..., Any],
    make_book: MakeBook,
    runs: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("New")
    asked = []
    monkeypatch.setattr(
        reading_options, "show", lambda _p, book, before_processing: asked.append(book.title) or "x"
    )
    open_app("New").on_process(None)
    assert (asked, runs) == (["New"], ["New"])


def test_cancelling_the_reading_options_cancels_the_run(
    open_app: Callable[..., Any],
    make_book: MakeBook,
    runs: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("New")
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: "")
    open_app("New").on_process(None)
    assert runs == []


def test_the_reading_options_can_be_skipped(
    open_app: Callable[..., Any],
    make_book: MakeBook,
    runs: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("New")
    frame = open_app("New")
    frame.settings["show_reading_options"] = False
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: pytest.fail("asked anyway"))
    frame.on_process(None)
    assert runs == ["New"]


def test_a_book_read_halfway_goes_on_without_asking(
    open_app: Callable[..., Any],
    make_book: MakeBook,
    runs: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("Half", pages=3, read=1)
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: pytest.fail("asked again"))
    open_app("Half").on_process(None)
    assert runs == ["Half"]


def test_a_finished_book_is_not_read_again(
    open_app: Callable[..., Any], make_book: MakeBook, runs: list[str], questions: Questions
) -> None:
    make_book("Done", pages=2, read=2)
    open_app("Done").on_process(None)
    assert runs == []
    assert "Reprocess pages" in questions.asked[0]


def test_without_a_key_it_says_where_to_enter_one(
    open_app: Callable[..., Any], make_book: MakeBook, runs: list[str], questions: Questions
) -> None:
    make_book("New")
    frame = open_app("New")
    frame.settings["gemini_api_keys"] = []
    frame.on_process(None)
    assert runs == []
    assert "Enter an API key in Settings" in questions.asked[0]


def test_one_book_at_a_time(
    open_app: Callable[..., Any],
    make_book: MakeBook,
    runs: list[str],
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("New")
    frame = open_app("New")
    monkeypatch.setattr(jobs.registry, "busy_reason", lambda: "Another book is being read.")
    frame.on_process(None)
    assert (runs, questions.asked) == ([], ["Another book is being read."])


def test_an_import_puts_the_book_in_the_library_and_offers_to_read_it(
    open_app: Callable[..., Any],
    runs: list[str],
    questions: Questions,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "Harbour Lights"
    source.mkdir()
    for name in ("1.png", "2.png"):
        Image.new("RGB", (60, 90), "white").save(source / name)
    frame = open_app()
    # The import works on a thread behind a progress window; here it runs at once, unseen.
    monkeypatch.setattr(threading.Thread, "start", lambda thread: thread.run())
    monkeypatch.setattr(threading.Thread, "is_alive", lambda thread: False)
    monkeypatch.setattr(threading.Thread, "join", lambda thread, timeout=None: None)
    monkeypatch.setattr(wx, "ProgressDialog", MagicMock())
    questions.answers = [wx.NO]
    frame._import(str(source), str(source), "Harbour Lights", kind="folder")
    assert [(book.title, book.page_count) for book in library.list_books()] == [
        ("Harbour Lights", 2)
    ]
    assert questions.asked[0].startswith("Imported 2 pages. Process the book now?")
    assert "character bank" in questions.asked[0]


def test_a_book_without_a_series_is_asked_for_one(
    open_app: Callable[..., Any], make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("Harbour Lights v1")
    monkeypatch.setattr(character_bank, "choose_series", lambda _parent, _book: "Harbour Lights")
    monkeypatch.setattr(character_bank.CharactersDialog, "ShowModal", lambda self: wx.ID_OK)
    open_app("Harbour Lights v1").on_character_bank(None)
    assert library.list_books()[0].series == "Harbour Lights"


def test_settings_that_moved_a_book_are_not_overwritten(
    open_app: Callable[..., Any], make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Settings can put books in a series, so the books held by the window are read again."""
    make_book("A")
    frame = open_app("A")

    def move_the_book(_dialog: Any) -> int:
        book = library.list_books()[0]
        book.series = "Harbour Lights"
        book.save()
        return int(wx.ID_CANCEL)

    monkeypatch.setattr(SettingsDialog, "ShowModal", move_the_book)
    frame.on_settings(None)
    assert frame.books[0].series == "Harbour Lights"


def test_changed_settings_are_saved(
    open_app: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def change(dialog: Any) -> int:
        dialog.settings["verbosity"] = "concise"
        return int(wx.ID_OK)

    monkeypatch.setattr(SettingsDialog, "ShowModal", change)
    open_app().on_settings(None)
    assert app_settings.load()["verbosity"] == "concise"


def test_closing_settings_with_an_empty_library_says_nothing(
    open_app: Callable[..., Any], questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new reader goes there first, for the key, and was told to select a book."""
    monkeypatch.setattr(SettingsDialog, "ShowModal", lambda self: wx.ID_CANCEL)
    open_app().on_settings(None)
    assert questions.asked == []


@pytest.mark.parametrize(("answer", "closes"), [(wx.YES, True), (wx.NO, False)])
def test_closing_while_a_book_is_read_asks_first(
    open_app: Callable[..., Any],
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    answer: int,
    closes: bool,
) -> None:
    frame = open_app()
    monkeypatch.setattr(jobs.registry, "is_busy", lambda: True)
    questions.answers = [answer]
    event = wx.CloseEvent(wx.wxEVT_CLOSE_WINDOW)
    event.Skip(False)
    frame.on_main_close(event)
    assert event.GetSkipped() is closes
    assert "still being processed" in questions.asked[0]
