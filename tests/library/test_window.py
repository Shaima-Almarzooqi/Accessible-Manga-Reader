from typing import Any

import pytest
import wx

from core import app_settings, jobs
from gui.library import MainFrame
from gui.settings import SettingsDialog
from tests.conftest import Keep, MakeBook, Questions, answers_with, choose, let_closed_windows_go

from .conftest import OpenApp, only_book, titles


def press(
    frame: Any, monkeypatch: pytest.MonkeyPatch, key: int, focus: Any = None, **held: bool
) -> bool:
    """Press a key in the window. Returns whether it goes on to the control with the focus."""
    monkeypatch.setattr(wx.Window, "FindFocus", lambda: focus or frame.book_list)
    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    event.SetKeyCode(key)
    for name in held:
        getattr(event, f"Set{name}Down")(True)
    frame.ProcessEvent(event)
    return bool(event.GetSkipped())


@pytest.mark.parametrize(
    ("key", "held"),
    [("R", {"Alt": True}), ("\r", {})],
)
def test_keys_that_read(
    open_app: OpenApp,
    make_book: MakeBook,
    readers: list[str],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    held: dict[str, bool],
) -> None:
    make_book("A", pages=1, read=1)
    assert not press(open_app("A"), monkeypatch, ord(key), **held)
    assert readers == ["A"]


@pytest.mark.parametrize("held", [{"Alt": True}, {"Control": True}])
def test_keys_that_process(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    held: dict[str, bool],
) -> None:
    make_book("A", pages=2, read=1)
    assert not press(open_app("A"), monkeypatch, ord("P"), **held)
    assert runs == [("A", None)]


def test_keys_of_another_window_are_left_to_it(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    keep: Keep,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The reader is a child of this window, and Alt+P means something else there."""
    make_book("A", pages=2, read=1)
    other = keep(wx.Frame(None))
    assert press(open_app("A"), monkeypatch, ord("P"), focus=wx.Button(other), Alt=True)
    assert runs == []


def test_arrows_stay_inside_the_list(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("A")
    make_book("B")
    assert not press(open_app("A"), monkeypatch, wx.WXK_UP)
    assert press(open_app("A"), monkeypatch, wx.WXK_DOWN)
    assert not press(open_app("A"), monkeypatch, wx.WXK_RIGHT)


def test_keys_in_the_list(
    open_app: OpenApp,
    make_book: MakeBook,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for title in "ABC":
        make_book(title)
    frame = open_app("A")

    def key(code: int, control: bool = False) -> None:
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(code)
        event.SetControlDown(control)
        frame.book_list.ProcessEvent(event)

    answers_with(monkeypatch, "TextEntryDialog", wx.ID_OK, GetValue=" New name ")
    key(wx.WXK_F2)
    assert titles() == ["B", "C", "New name"]
    key(ord("A"), control=True)
    assert len(frame.book_list.GetSelections()) == 3
    questions.answers = [wx.YES]
    key(wx.WXK_DELETE)
    assert "these 3 items" in questions.asked[0]
    assert titles() == []


def test_settings_that_moved_a_book_are_not_overwritten(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Settings can put books in a series, so the books held by the window are read again."""
    make_book("A")
    frame = open_app("A")

    def move_the_book(_dialog: Any) -> int:
        book = only_book()
        book.series = "Harbour Lights"
        book.save()
        return int(wx.ID_CANCEL)

    monkeypatch.setattr(SettingsDialog, "ShowModal", move_the_book)
    choose(frame, "Settings...")
    assert frame.book_list.books[0].series == "Harbour Lights"


def test_changed_settings_are_saved(open_app: OpenApp, monkeypatch: pytest.MonkeyPatch) -> None:
    def change(dialog: Any) -> int:
        dialog.settings["verbosity"] = "concise"
        return int(wx.ID_OK)

    monkeypatch.setattr(SettingsDialog, "ShowModal", change)
    choose(open_app(), "Settings...")
    assert app_settings.load()["verbosity"] == "concise"


def test_closing_settings_with_an_empty_library_says_nothing(
    open_app: OpenApp, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new reader goes there first, for the key, and was told to select a book."""
    monkeypatch.setattr(SettingsDialog, "ShowModal", lambda self: wx.ID_CANCEL)
    choose(open_app(), "Settings...")
    assert questions.asked == []


@pytest.mark.parametrize(("answer", "closes"), [(wx.YES, True), (wx.NO, False)])
def test_closing_while_a_book_is_read_asks_first(
    open_app: OpenApp,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    answer: int,
    closes: bool,
) -> None:
    frame = open_app()
    monkeypatch.setattr(jobs.registry, "is_busy", lambda: True)
    questions.answers = [answer]
    frame.Close()
    let_closed_windows_go()
    assert bool(frame) is not closes
    assert "still being processed" in questions.asked[0]


def test_a_new_reader_is_told_where_to_begin(
    keep: Keep, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wx, "CallAfter", lambda function, *rest: function(*rest))
    keep(MainFrame())
    assert questions.asked == []
    app_settings.save({**app_settings.load(), "gemini_api_keys": []})
    keep(MainFrame())
    assert questions.asked[0].startswith("Welcome to Accessible Manga Reader.")


def test_an_open_reader_does_not_put_old_settings_back(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reader opened before a key was added wiped that key with the first setting it saved."""
    monkeypatch.setattr(wx.TopLevelWindow, "Show", lambda _window: True)
    make_book("A", pages=2, read=2)
    frame = open_app("A")
    choose(frame, "Read")
    (reader,) = [child for child in frame.GetChildren() if isinstance(child, wx.Frame)]

    def add_a_key(dialog: Any) -> int:
        dialog.settings["gemini_api_keys"] = ["key", "new-key"]
        return int(wx.ID_OK)

    monkeypatch.setattr(SettingsDialog, "ShowModal", add_a_key)
    choose(frame, "Settings...")
    choose(reader, "Show panel labels")
    assert app_settings.load()["gemini_api_keys"] == ["key", "new-key"]
