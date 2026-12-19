"""Opens every window of the app, unseen, and holds it to the rules for the keyboard
and for a screen reader. A new window is found by itself and has to be added here."""

import importlib
import inspect
import pkgutil
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import pytest
import wx

import gui
from core import app_settings, series
from core.speech import Choice
from core.updating import Asset, Kind, Update
from gui import (
    ask_dialog,
    contact_dialog,
    html_view,
    reading_options,
    reprocess_dialog,
)
from gui import bank as bank_windows
from gui.library import MainFrame
from gui.processing import ProcessingWindow
from gui.reader import ReaderFrame
from gui.settings import SettingsDialog
from gui.speech.options import AudioOptionsDialog
from gui.speech.recording import RecordingWindow
from gui.updating.dialog import UpdateDialog
from gui.updating.download import UpdateDownloadWindow

from . import own_desktop
from .conftest import Keep, MakeBook, inside

SERIES = "Riverside Diary"
UPDATE = Update("9.9.9", "Better.", "https://example.com", [])
ASSET = Asset("app.zip", "https://example.com/app.zip", 1)


def bank() -> series.Series:
    record = series.blank_series(SERIES)
    series.set_character(record, "Ann", "Red hair.")
    series.save_series(record)
    return record


# How to open each window, given a book and the settings.
WINDOWS: dict[str, Callable[[Any, app_settings.Settings], Any]] = {
    "AskDialog": lambda book, settings: ask_dialog.AskDialog(None, book, settings, 1),
    "AudioOptionsDialog": lambda book, settings: AudioOptionsDialog(None, book, settings),
    "PicturesDialog": lambda book, settings: bank_windows.PicturesDialog(None, bank(), "Ann"),
    "CharactersDialog": lambda book, settings: bank_windows.CharactersDialog(None, SERIES),
    "ChooseSeriesDialog": lambda book, settings: bank_windows.ChooseSeriesDialog(None, SERIES),
    "BooksDialog": lambda book, settings: bank_windows.BooksDialog(None, SERIES),
    "HtmlViewFrame": lambda book, settings: html_view.HtmlViewFrame(
        None, "A Book", "<p>Text</p>", "book.html"
    ),
    "MainFrame": lambda book, settings: MainFrame(),
    "ContactDialog": lambda book, settings: contact_dialog.ContactDialog(None),
    "UpdateDownloadWindow": lambda book, settings: UpdateDownloadWindow(
        None, UPDATE, ASSET, Kind.FOLDER
    ),
    "UpdateDialog": lambda book, settings: UpdateDialog(None, UPDATE),
    "ProcessingWindow": lambda book, settings: ProcessingWindow(None, book, settings),
    "ReaderFrame": lambda book, settings: ReaderFrame(None, book, settings),
    "ReadingOptionsDialog": lambda book, settings: reading_options.ReadingOptionsDialog(
        None, book, settings
    ),
    "ReprocessDialog": lambda book, settings: reprocess_dialog.ReprocessDialog(None, book, 1),
    "SettingsDialog": lambda book, settings: SettingsDialog(None, settings),
    "RecordingWindow": lambda book, settings: RecordingWindow(
        None, book, settings, Choice("kokoro", "en-us", "af_heart", "", False), [], Path("book.mp3")
    ),
}


def classes_in_the_app() -> dict[str, type]:
    found = {}
    for found_module in pkgutil.walk_packages(gui.__path__, "gui."):
        if found_module.name == "gui.bases":  # what the windows are made of
            continue
        module = importlib.import_module(found_module.name)
        for name, value in vars(module).items():
            if (
                inspect.isclass(value)
                and issubclass(value, wx.TopLevelWindow)
                and value.__module__ == module.__name__
            ):
                found[name] = value
    return found


def open_window(name: str, keep: Keep, make_book: MakeBook) -> Any:
    book = make_book("A Book", pages=2, read=2)
    return keep(WINDOWS[name](book, app_settings.load()))


@pytest.fixture(params=sorted(WINDOWS))
def window(request: pytest.FixtureRequest, keep: Keep, make_book: MakeBook) -> Any:
    return open_window(request.param, keep, make_book)


@pytest.fixture(params=sorted(name for name in WINDOWS if name.endswith("Dialog")))
def dialog(request: pytest.FixtureRequest, keep: Keep, make_book: MakeBook) -> Any:
    return open_window(request.param, keep, make_book)


def test_no_window_can_reach_whoever_is_working() -> None:
    """On the normal desktop the focus jumps to every window here, and NVDA with it."""
    assert own_desktop.where_am_i() == own_desktop.NAME


def test_every_window_of_the_app_is_opened_here() -> None:
    assert set(classes_in_the_app()) == set(WINDOWS)


def test_it_has_a_title(window: Any) -> None:
    assert window.GetTitle().strip()


# Windows names a field, list or choice after the text placed just before it.
NAMED_BY_THE_TEXT_BEFORE = (wx.TextCtrl, wx.ComboBox, wx.Choice, wx.ListBox, wx.SpinCtrl)
NAMED_BY_THEMSELVES = (wx.Button, wx.CheckBox, wx.RadioBox)


def test_every_control_has_a_name_to_read_out(window: Any) -> None:
    nameless = []
    for parent in [window, *inside(window)]:
        before: Any = None
        for control in parent.GetChildren():
            if isinstance(control, NAMED_BY_THEMSELVES):
                named = bool(control.GetLabel().strip())
            elif isinstance(control, NAMED_BY_THE_TEXT_BEFORE):
                named = isinstance(before, wx.StaticText) and bool(before.GetLabel().strip())
            else:
                named = True
            if not named:
                nameless.append(type(control).__name__)
            before = control
    assert nameless == []


def alt_letters(labels: Iterable[str]) -> list[str]:
    """The letters that work with Alt, without "&&", which is an ordinary &."""
    parts = (label.replace("&&", "").partition("&")[2] for label in labels)
    return [after[0].lower() for after in parts if after]


def twice(letters: list[str]) -> list[str]:
    return sorted({letter for letter in letters if letters.count(letter) > 1})


def labels_at_once(window: Any) -> list[list[str]]:
    """The labels that can be on the screen together: of a tab, only one page is."""
    everything = list(inside(window))
    tabs = [page for book in everything if isinstance(book, wx.Notebook) for page in inside(book)]
    always = [control.GetLabel() for control in everything if control not in tabs]
    bar = window.GetMenuBar() if isinstance(window, wx.Frame) else None
    always += [title for _menu, title in bar.GetMenus()] if bar else []
    pages = [page for book in everything if isinstance(book, wx.Notebook) for page in book.Children]
    per_page = [always + [control.GetLabel() for control in inside(page)] for page in pages]
    # An open menu has letters of its own.
    menus = [menu.GetMenuItems() for menu, _title in bar.GetMenus()] if bar else []
    return [*(per_page or [always]), *([item.GetItemLabel() for item in menu] for menu in menus)]


def test_every_alt_letter_is_for_one_thing(window: Any) -> None:
    """With two, Alt only moves between them and presses neither. A translation picks its own."""
    assert [twice(alt_letters(labels)) for labels in labels_at_once(window)] == [
        [] for _ in labels_at_once(window)
    ]


def test_every_button_belongs_to_the_window_that_lays_it_out(window: Any) -> None:
    """A button whose sizer belongs to another window draws correctly and never gets a key."""
    strays = [
        control.GetLabel()
        for control in inside(window)
        if isinstance(control, wx.Button) and control.GetParent().GetSizer() is None
    ]
    assert strays == []


def test_enter_and_space_press_the_button_the_reader_is_on(
    dialog: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = next(c for c in inside(dialog) if isinstance(c, wx.Button)).GetParent()
    button = wx.Button(parent, label="Probe")
    pressed: list[Any] = []
    button.Bind(wx.EVT_BUTTON, pressed.append)
    monkeypatch.setattr(wx.Window, "FindFocus", lambda: button)
    for key in (wx.WXK_RETURN, wx.WXK_SPACE):
        event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
        event.SetKeyCode(key)
        dialog.ProcessEvent(event)
    assert len(pressed) == 2


def test_enter_and_escape_each_have_a_button(dialog: Any) -> None:
    accepts = dialog.FindWindow(dialog.GetAffirmativeId()) or dialog.GetDefaultItem()
    assert isinstance(accepts, wx.Button)
    assert isinstance(dialog.FindWindow(dialog.GetEscapeId()), wx.Button)
