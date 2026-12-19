"""The window a book is read in, used as a reader does: through its menus, keys and buttons."""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx
from PIL import Image

from core import app_settings, jobs, library
from gui import html_view
from gui.ask_dialog import AskDialog
from gui.processing import window as processing_window
from gui.reader import ReaderFrame
from gui.reprocess_dialog import ReprocessDialog

from .conftest import (
    Keep,
    MakeBook,
    Questions,
    answers_with,
    books_on_disk,
    choose,
    click,
    command,
    find,
    inside,
    items_in_the_bar,
    let_closed_windows_go,
)

# Places in the choice of pages to reprocess.
A_RANGE, THE_WHOLE_BOOK = 1, 2

OpenReader = Callable[..., Any]

NEXT, PREVIOUS = "Next", "Previous"
PAGES = "One page at a time"
PANELS = "One panel at a time"
WHOLE = "Entire book"
LABELS = "Show panel labels"

SCRIPTS = {
    1: 'Panel 1 (top): A door.\nAnn: "Hello."\nPanel 2 (bottom left): It opens.',
    2: "Panel 1: Rain.",
    3: "Panel 1 (top): A street.\nPanel 2 (middle): A car.\nPanel 3 (bottom): Gone.",
}


@pytest.fixture
def book(make_book: MakeBook) -> Any:
    return make_book("Harbour Lights", pages=4, scripts=dict(SCRIPTS))


@pytest.fixture
def open_reader(keep: Keep, book: Any) -> OpenReader:
    def start(view: str = "book", **settings: Any) -> Any:
        chosen: Any = {**app_settings.load(), "reader_view": view, **settings}
        return keep(ReaderFrame(None, book, chosen))

    return start


def field(frame: Any) -> Any:
    (text,) = [control for control in inside(frame) if isinstance(control, wx.TextCtrl)]
    return text


def shown(frame: Any) -> list[str]:
    return str(field(frame).GetValue()).split("\n")


def line(frame: Any) -> str:
    """What a screen reader reads out after a move: the line with the caret."""
    text = field(frame)
    _found, _column, row = text.PositionToXY(text.GetInsertionPoint())
    return str(text.GetLineText(row))


def press(frame: Any, key: int, control: bool = False) -> bool:
    """Press a key in the text. Returns whether it goes on to the text itself."""
    event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
    event.SetKeyCode(key)
    event.SetControlDown(control)
    field(frame).ProcessEvent(event)
    return bool(event.GetSkipped())


@pytest.fixture
def bells(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    rung: list[int] = []
    monkeypatch.setattr(wx, "Bell", lambda: rung.append(1))
    return rung


# Moving through a book.


def test_a_page_at_a_time(open_reader: OpenReader, bells: list[int]) -> None:
    frame = open_reader("page")
    assert shown(frame) == [
        "Page 1 of 4",
        "",
        "Panel 1 (top): A door.",
        'Ann: "Hello."',
        "Panel 2 (bottom left): It opens.",
    ]
    assert frame.GetTitle() == "Harbour Lights (Page 1 of 4) - Accessible Manga Reader"
    choose(frame, PREVIOUS)
    assert (line(frame), bells) == ("Page 1 of 4", [1])
    choose(frame, NEXT)
    click(frame, NEXT)
    press(frame, wx.WXK_PAGEDOWN)
    assert shown(frame) == ["Page 4 of 4", "", "(This page has not been processed yet.)"]
    press(frame, wx.WXK_PAGEDOWN)
    assert (line(frame), bells) == ("Page 4 of 4", [1, 1])
    press(frame, wx.WXK_PAGEUP)
    assert line(frame) == "Page 3 of 4"


def test_a_panel_at_a_time(open_reader: OpenReader, bells: list[int]) -> None:
    frame = open_reader("panel")
    press(frame, wx.WXK_PAGEUP)
    assert bells == [1]
    heard = [shown(frame)]
    for _ in range(3):
        press(frame, wx.WXK_PAGEDOWN)
        heard.append(shown(frame))
    assert heard == [
        ["Page 1 of 4, panel 1 of 2, top", "", "Panel 1 (top): A door.", 'Ann: "Hello."'],
        ["Page 1 of 4, panel 2 of 2, bottom left", "", "Panel 2 (bottom left): It opens."],
        ["Page 2 of 4, panel 1 of 1", "", "Panel 1: Rain."],
        ["Page 3 of 4, panel 1 of 3, top", "", "Panel 1 (top): A street."],
    ]
    choose(frame, PREVIOUS)
    click(frame, PREVIOUS)
    assert line(frame) == "Page 1 of 4, panel 2 of 2, bottom left"
    choose(frame, "Last page")
    press(frame, wx.WXK_PAGEDOWN)
    assert (line(frame), bells) == ("Page 4 of 4, panel 1 of 1", [1, 1])
    choose(frame, "First page")
    assert line(frame) == "Page 1 of 4, panel 1 of 2, top"


def test_the_whole_book_moves_by_page(open_reader: OpenReader, bells: list[int]) -> None:
    frame = open_reader()
    assert (line(frame), frame.GetTitle()) == (
        "Harbour Lights",
        "Harbour Lights - Accessible Manga Reader",
    )
    choose(frame, NEXT)
    click(frame, NEXT)
    assert line(frame) == "Page 3 of 4"
    text = field(frame)
    text.SetInsertionPoint(text.GetInsertionPoint() + 30)
    choose(frame, PREVIOUS)
    assert line(frame) == "Page 3 of 4"  # first back to the start of the page
    choose(frame, PREVIOUS)
    assert line(frame) == "Page 2 of 4"
    click(frame, "Last")
    choose(frame, NEXT)
    assert (line(frame), bells) == ("Page 4 of 4", [1])
    click(frame, "First")
    assert line(frame) == "Page 1 of 4"


def test_in_the_whole_book_page_down_belongs_to_the_text(open_reader: OpenReader) -> None:
    assert press(open_reader(), wx.WXK_PAGEDOWN)
    assert press(open_reader("page"), wx.WXK_PAGEDOWN, control=True)
    assert not press(open_reader("page"), wx.WXK_PAGEDOWN)


def test_another_view_stays_on_the_page(open_reader: OpenReader) -> None:
    frame = open_reader()
    choose(frame, NEXT)
    choose(frame, NEXT)
    choose(frame, PANELS)
    press(frame, wx.WXK_PAGEDOWN)
    assert line(frame) == "Page 3 of 4, panel 2 of 3, middle"
    choose(frame, PAGES)
    assert line(frame) == "Page 3 of 4"
    choose(frame, WHOLE)
    assert line(frame) == "Page 3 of 4"
    assert len(shown(frame)) > 10
    assert command(frame, WHOLE).IsChecked()


@pytest.mark.parametrize("view", ["book", "page", "panel"])
@pytest.mark.parametrize(
    ("typed", "result", "lands", "said"),
    [
        (" 3 ", wx.ID_OK, 3, []),
        ("5", wx.ID_OK, 2, ["There is no page 5."]),
        ("x", wx.ID_OK, 2, ["There is no page x."]),
        ("3", wx.ID_CANCEL, 2, []),
    ],
)
def test_going_to_a_page(
    open_reader: OpenReader,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    view: str,
    typed: str,
    result: int,
    lands: int,
    said: list[str],
) -> None:
    frame = open_reader(view)
    press(frame, wx.WXK_PAGEDOWN)
    choose(frame, "First page")
    for _ in range(2 if view == "panel" else 1):
        choose(frame, NEXT)
    answers_with(monkeypatch, "TextEntryDialog", result, GetValue=typed)
    choose(frame, "Go to page...")
    assert line(frame).startswith(f"Page {lands} of 4")
    assert questions.asked == said


def test_going_to_a_page_that_is_left_out_says_so(
    open_reader: OpenReader, book: Any, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    book.choose_pages([1, 2, 4])
    frame = open_reader("page")
    answers_with(monkeypatch, "TextEntryDialog", wx.ID_OK, GetValue="3")
    choose(frame, "Go to page...")
    assert line(frame) == "Page 1 of 4"
    assert questions.asked == [
        "Page 3 is left out of this book. Reading options in the library can bring it back."
    ]
    book.choose_pages(book.pages)
    choose(frame, "Go to page...")
    assert line(frame) == "Page 3 of 4"


def test_finding_goes_on_from_here_and_starts_over(
    open_reader: OpenReader, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    frame = open_reader()
    dialog = answers_with(monkeypatch, "TextEntryDialog", wx.ID_OK, GetValue="a D")
    found = []
    for needle in ("panel 1", "panel 1", "panel 1", "panel 1", "nowhere", ""):
        dialog.GetValue.return_value = needle
        choose(frame, "Find...")
        found.append(line(frame))
    assert found[:4] == [
        "Panel 1 (top): A door.",
        "Panel 1: Rain.",
        "Panel 1 (top): A street.",
        "Panel 1 (top): A door.",
    ]
    assert field(frame).GetStringSelection() == "Panel 1"
    assert found[4:] == [found[3]] * 2
    assert questions.asked == ["'nowhere' was not found."]


def test_finding_needs_the_whole_book(open_reader: OpenReader, questions: Questions) -> None:
    choose(open_reader("page"), "Find...")
    assert "switch the View menu to Entire book first" in questions.asked[0]


@pytest.mark.parametrize("view", ["book", "page", "panel"])
def test_after_every_move_the_focus_is_in_the_text(
    open_reader: OpenReader, monkeypatch: pytest.MonkeyPatch, view: str
) -> None:
    """Whoever pressed the button wants to read the page, not to stay on the button."""
    frame = open_reader(view)
    focused: list[Any] = []
    monkeypatch.setattr(wx.TextCtrl, "SetFocus", lambda text: focused.append(text))
    for label in (NEXT, PREVIOUS, "Last", "First"):
        click(frame, label)
    assert focused == [field(frame)] * 4


# How it is shown.


@pytest.mark.parametrize(
    ("view", "without"),
    [("page", "A door."), ("panel", "A door."), ("book", "Harbour Lights")],
)
def test_panel_labels_can_go(open_reader: OpenReader, view: str, without: str) -> None:
    frame = open_reader(view)
    assert "Panel 1 (top): A door." in shown(frame)
    choose(frame, LABELS)
    assert without in shown(frame)
    assert "Panel 1" not in field(frame).GetValue()
    assert app_settings.load()["show_panel_labels"] is False
    assert not command(frame, LABELS).IsChecked()
    choose(frame, LABELS)
    assert "Panel 1 (top): A door." in shown(frame)


def test_a_story_has_no_labels_to_show(
    open_reader: OpenReader, book: Any, bells: list[int]
) -> None:
    book.script_style = "story"
    frame = open_reader()
    assert not command(frame, LABELS).IsEnabled()
    choose(frame, LABELS)
    assert bells == [1]


def test_the_view_of_the_settings_is_the_one_it_opens_with(open_reader: OpenReader) -> None:
    for view, label in (("book", WHOLE), ("page", PAGES), ("panel", PANELS)):
        assert command(open_reader(view), label).IsChecked()


# Closing.


def test_closing_keeps_the_place(open_reader: OpenReader) -> None:
    frame = open_reader()
    choose(frame, NEXT)
    place = field(frame).GetInsertionPoint()
    press(frame, wx.WXK_ESCAPE)
    let_closed_windows_go()
    assert not frame
    (kept,) = books_on_disk()
    assert (kept.last_position, kept.last_page) == (place, 2)
    choose(frame := open_reader("panel"), NEXT)
    click(frame, "Close")
    (kept,) = books_on_disk()
    assert (kept.last_position, kept.last_page, kept.last_panel) == (place, 3, 0)


def test_it_opens_where_it_was_closed(open_reader: OpenReader, book: Any) -> None:
    book.last_page, book.last_position = 1, 20
    assert line(open_reader("page")) == "Page 1 of 4"
    assert field(open_reader()).GetInsertionPoint() == 20
    book.last_page = 3
    assert line(open_reader()) == "Page 3 of 4"
    book.last_page, book.last_panel, book.last_position = 99, 99, 99999
    assert line(open_reader("page")) == "Page 4 of 4"
    assert line(open_reader("panel")) == "Page 4 of 4, panel 1 of 1"
    frame = open_reader()
    assert field(frame).GetInsertionPoint() == field(frame).GetLastPosition()


# The model, once more.


class Runs:
    """Stands in for the window a book is processed in."""

    def __init__(self) -> None:
        self.started: list[tuple[str, Any]] = []
        self.finish: Callable[[], None] = lambda: None

    def window(
        self, _parent: Any, book: Any, _settings: Any, pages: Any, on_closed: Any
    ) -> MagicMock:
        self.started.append((book.title, pages))

        def finish() -> None:
            jobs.registry.finish()
            on_closed(False)

        self.finish = finish
        return MagicMock()


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch) -> Iterator[Runs]:
    stand_in = Runs()
    monkeypatch.setattr(processing_window, "ProcessingWindow", stand_in.window)
    yield stand_in
    jobs.registry.finish()


@pytest.fixture
def reprocess(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[int]]:
    """Answers the window that asks which pages. Returns the pages it proposed."""
    proposed: list[int] = []

    def answer(scope: int, pages: list[int], result: int = wx.ID_OK) -> list[int]:
        def show(dialog: Any) -> int:
            proposed.append(dialog.choice.current_page)
            find(dialog, "Pages to reprocess").SetSelection(scope)
            dialog.pages = pages
            return result

        monkeypatch.setattr(ReprocessDialog, "ShowModal", show)
        return proposed

    return answer


AGAIN = "Reprocess pages..."


def test_some_pages_are_read_again_and_shown(
    open_reader: OpenReader, book: Any, runs: Runs, reprocess: Callable[..., list[int]]
) -> None:
    frame = open_reader()
    choose(frame, NEXT)
    book.character_notes = "Ann: red hair"
    proposed = reprocess(A_RANGE, [2, 4])
    choose(frame, AGAIN)
    assert (proposed, runs.started) == ([2], [("Harbour Lights", [2])])
    assert (sorted(book.scripts), book.character_notes) == ([1, 3], "Ann: red hair")
    book.scripts[2] = "Panel 1 (top): Snow."
    runs.finish()
    assert "Panel 1 (top): Snow." in shown(frame)
    assert line(frame) == "Page 2 of 4"


def test_the_whole_book_is_read_again(
    open_reader: OpenReader, book: Any, runs: Runs, reprocess: Callable[..., list[int]]
) -> None:
    reprocess(THE_WHOLE_BOOK, [])
    choose(open_reader(), AGAIN)
    assert (book.scripts, runs.started) == ({}, [("Harbour Lights", None)])


def test_nothing_is_read_again_when_there_is_nothing_to_replace(
    open_reader: OpenReader,
    book: Any,
    questions: Questions,
    runs: Runs,
    reprocess: Callable[..., list[int]],
) -> None:
    reprocess(A_RANGE, [1], wx.ID_CANCEL)
    choose(open_reader(), AGAIN)
    assert len(book.scripts) == 3
    reprocess(A_RANGE, [4])
    choose(open_reader(), AGAIN)
    assert "have not been processed yet" in questions.asked[0]
    jobs.registry.start(book)
    choose(open_reader(), AGAIN)
    assert "is being processed right now" in questions.asked[1]
    jobs.registry.finish()
    book.delete_page_images()
    choose(open_reader(), AGAIN)
    assert "no stored page images" in questions.asked[2]
    assert runs.started == []


MORE = "Import more pages..."


@pytest.fixture
def image(tmp_path: Path) -> str:
    Image.new("RGB", (60, 90), "white").save(tmp_path / "more.png")
    return str(tmp_path / "more.png")


def test_a_book_of_images_can_grow(
    open_reader: OpenReader,
    book: Any,
    questions: Questions,
    runs: Runs,
    monkeypatch: pytest.MonkeyPatch,
    image: str,
) -> None:
    assert MORE not in [item.GetItemLabelText() for item in items_in_the_bar(open_reader())]
    book.source_kind = "images"
    frame = open_reader("page")
    dialog = answers_with(monkeypatch, "FileDialog", wx.ID_CANCEL, GetPaths=[image])
    choose(frame, MORE)
    assert book.page_count == 4
    dialog.ShowModal.return_value = wx.ID_OK
    questions.answers = [wx.NO, wx.YES]
    choose(frame, MORE)
    assert (line(frame), runs.started) == ("Page 1 of 5", [])
    choose(frame, MORE)
    assert runs.started == [("Harbour Lights", [6])]
    assert questions.asked == [
        "1 page added, now 5. Process it now?",
        "1 page added, now 6. Process it now?",
    ]
    dialog.GetPaths.return_value = ["C:/nowhere/at-all.png"]
    runs.finish()
    choose(frame, MORE)
    assert questions.asked[2].startswith("Those images could not be added: ")


def test_a_question_is_about_the_page_that_is_open(
    open_reader: OpenReader, book: Any, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[int] = []

    def show(dialog: Any) -> int:
        asked.append(dialog.current_page)
        return int(wx.ID_CANCEL)

    monkeypatch.setattr(AskDialog, "ShowModal", show)
    frame = open_reader()
    choose(frame, NEXT)
    choose(frame, "Ask about this page...")
    click(open_reader("page"), "Ask...")
    assert asked == [2, 1]
    book.delete_page_images()
    choose(frame, "Ask about this page...")
    assert "Asking needs the original page images" in questions.asked[0]


# Other ways to read it.


def test_the_book_opens_as_a_web_page_in_its_own_language(
    open_reader: OpenReader, book: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The language decides in which voice it is read."""
    book.output_language = "Arabic"
    opened: list[tuple[str, str]] = []

    def view(_parent: Any, title: str, html: str, name: str) -> MagicMock:
        opened.append((title, name))
        assert "A door." in html
        assert '<html lang="ar" dir="rtl">' in html
        return MagicMock()

    monkeypatch.setattr(html_view, "HtmlViewFrame", view)
    choose(open_reader(), "Open HTML view")
    click(open_reader(), "HTML view")
    assert opened == [("Harbour Lights - HTML view", "Harbour Lights.html")] * 2


def test_the_export_button_offers_what_the_menu_does(
    open_reader: OpenReader, monkeypatch: pytest.MonkeyPatch
) -> None:
    offered: list[str] = []
    monkeypatch.setattr(
        ReaderFrame,
        "PopupMenu",
        lambda _frame, menu: offered.extend(i.GetItemLabelText() for i in menu.GetMenuItems()),
    )
    frame = open_reader()
    click(frame, "Export...")
    submenu = command(frame, "Export").GetSubMenu()
    assert offered == [item.GetItemLabelText() for item in submenu.GetMenuItems()]


def test_it_opens_at_the_panel_where_it_was_closed(open_reader: OpenReader, book: Any) -> None:
    frame = open_reader("panel")
    choose(frame, "First page")
    choose(frame, NEXT)
    click(frame, "Close")
    assert line(open_reader("panel")) == "Page 1 of 4, panel 2 of 2, bottom left"


@pytest.mark.parametrize("view", ["book", "page", "panel"])
def test_pages_that_are_left_out_are_not_in_the_reader(
    open_reader: OpenReader, book: Any, bells: list[int], view: str
) -> None:
    """Also when that was chosen while it was open."""
    frame = open_reader(view)
    book.choose_pages([2, 4])
    frame.pages.reload()
    assert "Page 2 of 4" in line(frame)
    choose(frame, PREVIOUS)
    assert "Page 2 of 4" in line(frame)
    choose(frame, NEXT)
    assert "Page 4 of 4" in line(frame)
    assert bells == ([] if view == "book" else [1])
    assert "A street." not in field(frame).GetValue()


def test_letters_outside_the_basic_plane_do_not_shift_the_pages(
    open_reader: OpenReader, book: Any
) -> None:
    """Windows counts such a letter as two."""
    book.scripts[1] = "Panel 1 (top): \U0001f3b5\U0001f3b5\U0001f3b5 A song."
    frame = open_reader()
    choose(frame, NEXT)
    assert line(frame) == "Page 2 of 4"
    text = field(frame)
    assert text.GetRange(text.GetInsertionPoint(), text.GetInsertionPoint() + 6) == "Page 2"


def test_reading_goes_on_at_the_same_line_when_other_pages_were_read_again(
    open_reader: OpenReader, book: Any, runs: Runs, reprocess: Callable[..., list[int]]
) -> None:
    frame = open_reader()
    reprocess(A_RANGE, [1])
    choose(frame, AGAIN)
    choose(frame, "Last page")
    choose(frame, PREVIOUS)
    text = field(frame)
    text.SetInsertionPoint(text.GetInsertionPoint() + len("Page 3 of 4\n") + 3)
    assert line(frame) == "Panel 1 (top): A street."
    book.scripts[1] = "Panel 1 (top): Something much longer than it was before."
    runs.finish()
    assert line(frame) == "Panel 1 (top): A street."


def test_a_story_stays_a_story_when_it_is_read_again(
    open_reader: OpenReader, book: Any, runs: Runs, reprocess: Callable[..., list[int]]
) -> None:
    book.script_style = "story"
    reprocess(THE_WHOLE_BOOK, [])
    choose(open_reader(), AGAIN)
    assert book.style == "story"


def test_the_view_that_was_chosen_is_kept(open_reader: OpenReader) -> None:
    choose(open_reader(), PANELS)
    assert app_settings.load()["reader_view"] == "panel"


def test_a_page_that_was_read_again_starts_at_its_first_line(
    open_reader: OpenReader, book: Any, runs: Runs, reprocess: Callable[..., list[int]]
) -> None:
    frame = open_reader()
    reprocess(A_RANGE, [1])
    choose(frame, AGAIN)
    field(frame).SetInsertionPoint(len("Harbour Lights\n\nPage 1 of 4\n") + 3)
    book.scripts[1] = "Panel 1 (top): Another door."
    runs.finish()
    assert line(frame) == "Page 1 of 4"


def test_a_story_read_again_by_panel_gets_its_labels_back(
    open_reader: OpenReader, book: Any, runs: Runs, reprocess: Callable[..., list[int]]
) -> None:
    """Ctrl+L has to work at once, not only after the menu was opened."""
    book.script_style = "story"
    frame = open_reader()
    item = command(frame, LABELS)
    reprocess(THE_WHOLE_BOOK, [])
    choose(frame, AGAIN)
    book.script_style = "panel"
    assert not item.IsEnabled()
    runs.finish()
    assert item.IsEnabled()


def test_without_a_key_nothing_is_thrown_away(
    open_reader: OpenReader,
    book: Any,
    questions: Questions,
    runs: Runs,
    reprocess: Callable[..., list[int]],
) -> None:
    """The pages were cleared first, and then there was nobody to read them again."""
    reprocess(THE_WHOLE_BOOK, [])
    choose(open_reader(gemini_api_keys=[]), AGAIN)
    assert (len(book.scripts), runs.started) == (3, [])
    assert "Enter an API key in Settings" in questions.asked[0]


def test_a_reader_of_a_book_that_was_deleted_can_be_closed(
    open_reader: OpenReader, book: Any
) -> None:
    """It had nowhere to save the place, and stayed open for ever."""
    frame = open_reader()
    library.delete_book(book)
    click(frame, "Close")
    let_closed_windows_go()
    assert not frame


def test_a_book_can_be_read_while_it_is_read_again(
    open_reader: OpenReader, runs: Runs, reprocess: Callable[..., list[int]]
) -> None:
    frame = open_reader("page")
    reprocess(THE_WHOLE_BOOK, [])
    choose(frame, AGAIN)
    runs.finish()  # on a key that is used up, say
    assert shown(frame)[2:4] == [
        "(This page is still to be processed again. This is its old text.)",
        "Panel 1 (top): A door.",
    ]
