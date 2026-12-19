"""Keeps every test away from the reader's own books, settings and keys."""

import os
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import requests
import wx
import wx.html2
from PIL import Image

from core import app_settings, diagnostics, key_store, library
from tests.internet import Internet
from tests.own_desktop import move_there

move_there()

# Set before a test starts; the app reads both at call time.
_HOME = tempfile.TemporaryDirectory(prefix="amr-tests-", ignore_cleanup_errors=True)
os.environ["APPDATA"] = _HOME.name
os.environ["LOCALAPPDATA"] = _HOME.name

# Nor may a test find, and spend, the keys of whoever runs it.
for _name in [name for name in os.environ if name.endswith("_API_KEY")]:
    del os.environ[_name]

MakeBook = Callable[..., Any]
Keep = Callable[[Any], Any]


class WebViewStandIn(wx.Panel):
    """Takes the place of a view of HTML."""

    def SetPage(self, html: str, _address: str) -> None:
        self.html = html


@pytest.fixture(autouse=True)
def nothing_on_screen(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test that would really open a window fails at once.

    It would wait for an answer nobody gives, and take the focus from whoever is
    at the keyboard. A test that expects a question uses `questions` or replaces
    the ShowModal of the dialog it expects.
    """

    def refuse(*args: Any, **_named: Any) -> None:
        pytest.fail(f"this test opens a real window: {args[0]!r}")

    monkeypatch.setattr(wx, "MessageBox", refuse)
    monkeypatch.setattr(wx, "ProgressDialog", refuse)
    # The windows of Windows itself, such as the one that asks for a text, have one of their own.
    for kind in [
        kind for kind in vars(wx).values() if "ShowModal" in getattr(kind, "__dict__", ())
    ]:
        monkeypatch.setattr(kind, "ShowModal", refuse)
    monkeypatch.setattr(wx.TopLevelWindow, "Show", refuse)
    # Each would start Edge behind the scenes, on the normal desktop.
    monkeypatch.setattr(wx.html2.WebView, "New", WebViewStandIn)


@pytest.fixture(autouse=True)
def mistakes_in_windows(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """What goes wrong in the handler of a key or button, which wxWidgets only prints."""
    raised: list[BaseException] = []
    monkeypatch.setattr(sys, "excepthook", lambda _kind, error, _trace: raised.append(error))
    yield
    if raised:
        raise raised[0]


@pytest.fixture(autouse=True)
def windows_keys(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Stands in for the Credential Manager, where the keys of whoever works here may be."""
    entries: dict[str, str] = {}

    def write(entry: str, _service: str, key: str) -> None:
        entries[entry] = key

    monkeypatch.setattr(key_store, "_read", lambda entry: entries.get(entry, ""))
    monkeypatch.setattr(key_store, "_write", write)
    monkeypatch.setattr(key_store, "_delete", entries.pop)
    return entries


@pytest.fixture
def app_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty library of its own, with settings that start nothing by themselves."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    app_settings.save(
        {**app_settings.DEFAULTS, "gemini_api_keys": ["key"], "check_updates_on_start": False}
    )
    return tmp_path


@pytest.fixture
def read_log(app_data: Path) -> Iterator[Callable[[], str]]:
    """Turns the log on, and gives what is in it."""
    settings = {"detailed_log": True, "provider": "gemini"}
    diagnostics.start(settings)
    (file,) = diagnostics.logs_dir().glob("log-*.txt")
    yield lambda: file.read_text(encoding="utf-8")
    diagnostics.start({"detailed_log": False})


@pytest.fixture
def make_book(app_data: Path) -> MakeBook:
    """Puts a book in the library: so many pages, of which so many are read."""

    def make(title: str, pages: int = 2, read: int = 0, **attributes: Any) -> Any:
        book = library.create_book(title.lower().replace(" ", "-"), title, f"C:/comics/{title}.cbz")
        folder = Path(book.workspace) / "pages"
        folder.mkdir()
        for number in range(1, pages + 1):
            Image.new("RGB", (60, 90), "white").save(folder / f"{number:04d}.jpg")
        book.detect_page_count()
        book.scripts = {n: f'Panel 1 (top): A door.\nAnn: "Page {n}."' for n in range(1, read + 1)}
        for name, value in attributes.items():
            setattr(book, name, value)
        book.save()
        return book

    return make


def books_on_disk() -> list[library.Book]:
    """As the app finds them tomorrow: read again, and not the ones that are in use."""
    return [library.Book.load(book.workspace) for book in library.list_books()]


@dataclass
class Questions:
    """What the app said in message boxes, and what the reader answers to them."""

    asked: list[str] = field(default_factory=list)
    answers: list[int] = field(default_factory=list)

    def show(self, message: str, *_rest: Any, **_named: Any) -> int:
        self.asked.append(message)
        return self.answers.pop(0) if self.answers else wx.OK


@pytest.fixture
def internet(monkeypatch: pytest.MonkeyPatch) -> Internet:
    """Answers what the test tells it to, and lets the waiting pass at once."""
    replaced = Internet()
    monkeypatch.setattr(requests, "post", replaced.post)
    monkeypatch.setattr(requests, "get", replaced.get)
    monkeypatch.setattr(time, "sleep", replaced.sleep)
    return replaced


@pytest.fixture
def questions(monkeypatch: pytest.MonkeyPatch) -> Questions:
    recorder = Questions()
    monkeypatch.setattr(wx, "MessageBox", recorder.show)
    return recorder


@pytest.fixture(scope="session")
def app() -> wx.App:
    """What every window needs to exist. One serves all tests; none shows a window."""
    return wx.App()


@pytest.fixture
def keep(app: wx.App, app_data: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Keep]:
    """Holds the windows a test opens and destroys them after it.

    Nothing they would do in the background starts: no processing, no download.
    """
    monkeypatch.setattr(threading.Thread, "start", lambda self: None)
    opened: list[Any] = []

    def hold(window: Any) -> Any:
        opened.append(window)
        return window

    yield hold
    for window in opened:
        if window:
            window.Destroy()


class Threads:
    """The threads a window starts. They do their work when the test says so, on this thread."""

    def __init__(self) -> None:
        self.alive: list[threading.Thread] = []

    def work(self) -> None:
        """Do the work of the one that was started last."""
        self.alive[-1].run()
        self.alive.pop()


@pytest.fixture
def threads(keep: Keep, monkeypatch: pytest.MonkeyPatch) -> Threads:
    started = Threads()
    monkeypatch.setattr(threading.Thread, "start", lambda thread: started.alive.append(thread))
    monkeypatch.setattr(threading.Thread, "is_alive", lambda thread: thread in started.alive)
    monkeypatch.setattr(wx, "CallAfter", lambda function, *rest: function(*rest))
    return started


def press_key(window: Any, monkeypatch: pytest.MonkeyPatch, key: int, focus: Any) -> bool:
    """Press a key while the focus is there. Returns whether it goes on to that control."""
    monkeypatch.setattr(wx.Window, "FindFocus", lambda: focus)
    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    event.SetKeyCode(key)
    window.ProcessEvent(event)
    return bool(event.GetSkipped())


def let_closed_windows_go() -> None:
    """wxWidgets destroys a closed window only when it has nothing else to do."""
    loop = wx.GUIEventLoop()
    with wx.EventLoopActivator(loop):
        loop.ProcessIdle()


@pytest.fixture
def ended(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The answers dialogs closed with. They were never shown, so they cannot really close."""
    codes: list[int] = []
    monkeypatch.setattr(wx.Dialog, "EndModal", lambda self, code: codes.append(code))
    return codes


def answers_with(monkeypatch: pytest.MonkeyPatch, dialog: str, result: int, **values: Any) -> Any:
    """Replace a dialog of wxWidgets by one that is closed at once with this result."""
    opened = MagicMock()
    opened.ShowModal.return_value = result
    for name, value in values.items():
        getattr(opened, name).return_value = value
    monkeypatch.setattr(wx, dialog, MagicMock(return_value=opened))
    return opened


def inside(window: Any) -> Iterator[Any]:
    for child in window.GetChildren():
        yield child
        yield from inside(child)


def items(menu: Any) -> Iterator[Any]:
    for item in menu.GetMenuItems():
        yield item
        if item.GetSubMenu():
            yield from items(item.GetSubMenu())


def items_in_the_bar(frame: Any) -> list[Any]:
    """What a reader finds there, with the ticks as they are when a menu opens."""
    frame.ProcessEvent(wx.MenuEvent(wx.wxEVT_MENU_OPEN))
    return [item for menu, _title in frame.GetMenuBar().GetMenus() for item in items(menu)]


def command(frame: Any, label: str) -> Any:
    """The item of the menu bar with this label."""
    (item,) = [item for item in items_in_the_bar(frame) if item.GetItemLabelText() == label]
    return item


def choose(frame: Any, label: str) -> None:
    """Choose a command in the menu bar."""
    frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, command(frame, label).GetId()))


def find(window: Any, label: str) -> Any:
    """The control a screen reader calls this: by its own label, or the text before it."""
    before = ""
    for control in inside(window):
        own = wx.Control.RemoveMnemonics(control.GetLabel())
        if isinstance(control, wx.StaticText):
            before = own
            continue
        names_itself = isinstance(control, wx.Button | wx.CheckBox | wx.RadioBox)
        if (own if names_itself else before).startswith(label):
            return control
        before = ""
    raise AssertionError(f"nothing is called {label!r}")


def click(window: Any, label: str) -> None:
    """Press the button with this label."""
    button = find(window, label)
    button.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, button.GetId()))
