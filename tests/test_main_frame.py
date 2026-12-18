"""The library window, used as a reader does: through its menus, keys and buttons."""

import shutil
import threading
import webbrowser
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx
from PIL import Image

from core import app_settings, config, jobs, library, updates
from gui import character_bank, main_frame, reading_options
from gui.settings_dialog import SettingsDialog

from .conftest import Keep, MakeBook, Questions, let_closed_windows_go

# Where the window finds what it opens.
OPENS = main_frame

OpenApp = Callable[..., Any]


@pytest.fixture
def open_app(keep: Keep) -> OpenApp:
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


def items(menu: Any) -> Iterator[Any]:
    for item in menu.GetMenuItems():
        yield item
        if item.GetSubMenu():
            yield from items(item.GetSubMenu())


def command(frame: Any, label: str) -> Any:
    """The item of the menu bar with this label."""
    (item,) = [
        item
        for menu, _title in frame.GetMenuBar().GetMenus()
        for item in items(menu)
        if item.GetItemLabelText() == label
    ]
    return item


def choose(frame: Any, label: str) -> None:
    """Choose a command in the menu bar."""
    frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, command(frame, label).GetId()))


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


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    """The books that processing was started for, with the pages that were chosen."""
    started: list[tuple[str, Any]] = []

    def start(_parent: Any, book: Any, _settings: Any, pages: Any = None, **_rest: Any) -> bool:
        started.append((book.title, pages))
        return True

    monkeypatch.setattr(OPENS, "start_processing", start)
    return started


@pytest.fixture
def readers(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The books a reader window was opened for."""
    opened: list[str] = []

    def reader(_parent: Any, book: Any, _settings: Any) -> MagicMock:
        opened.append(book.title)
        return MagicMock()

    monkeypatch.setattr(OPENS, "ReaderFrame", reader)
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
    return str(frame.books[frame.book_list.GetSelections()[0]].title)


def only_book() -> Any:
    (book,) = library.list_books()
    return book


# Choosing a book.

ONE_BOOK = ["Read", "Process or resume", "Rename...", "Reprocess pages...", "Move up"]


@pytest.mark.parametrize("label", [*ONE_BOOK, "Reading options for this book...", "Text file..."])
def test_a_command_for_a_book_asks_to_select_one(
    open_app: OpenApp, make_book: MakeBook, questions: Questions, label: str
) -> None:
    make_book("A")
    make_book("B")
    choose(open_app(), label)
    choose(open_app("A", "B"), label)
    assert questions.asked == [
        "Select a book in the library first.",
        "Several items are selected. Select a single one for this action.",
    ]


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


# Changing the library.


@pytest.mark.parametrize(
    ("removed", "then_on"),
    [(("C",), "B"), (("D",), "C"), (("A",), "B"), (("B", "D"), "A")],
)
def test_removing_books_keeps_your_place(
    open_app: OpenApp,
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
    choose(frame, "Delete...")
    assert titles() == [title for title in "ABCD" if title not in removed]
    assert selected_title(frame) == then_on


@pytest.mark.parametrize(
    ("kind", "says"),
    [("book", "Delete the book 'A'"), ("images", "imported images 'A'"), ("folder", "folder 'A'")],
)
def test_removing_asks_first(
    open_app: OpenApp, make_book: MakeBook, questions: Questions, kind: str, says: str
) -> None:
    make_book("A", source_kind=kind)
    questions.answers = [wx.NO]
    choose(open_app("A"), "Delete...")
    assert titles() == ["A"]
    assert says in questions.asked[0]


def test_nothing_is_removed_while_it_is_read(
    open_app: OpenApp,
    make_book: MakeBook,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("A")
    monkeypatch.setattr(jobs.registry, "blocked_reason", lambda _book: "It is being read.")
    for label in ("Delete...", "Free up space (remove page images)...", "Reprocess pages..."):
        choose(open_app("A"), label)
    assert questions.asked == ["It is being read."] * 3
    assert titles() == ["A"]


def test_without_a_selection_there_is_nothing_to_remove(
    open_app: OpenApp, questions: Questions
) -> None:
    choose(open_app(), "Delete...")
    assert questions.asked == ["Select at least one item to remove."]


@pytest.mark.parametrize(
    ("typed", "result", "title"),
    [(" New ", wx.ID_OK, "New"), ("  ", wx.ID_OK, "A"), ("New", wx.ID_CANCEL, "A")],
)
def test_renaming(
    open_app: OpenApp,
    make_book: MakeBook,
    monkeypatch: pytest.MonkeyPatch,
    typed: str,
    result: int,
    title: str,
) -> None:
    make_book("A")
    answers_with(monkeypatch, "TextEntryDialog", result, GetValue=typed)
    choose(open_app("A"), "Rename...")
    assert titles() == [title]


def test_moving_a_book_stays_on_it_and_rings_at_the_end(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    rings: list[int] = []
    monkeypatch.setattr(wx, "Bell", lambda: rings.append(1))
    for title in "ABC":
        make_book(title)
    frame = open_app("B")
    choose(frame, "Move up")
    assert (titles(), selected_title(frame), rings) == (["B", "A", "C"], "B", [])
    choose(frame, "Move up")
    assert (titles(), rings) == (["B", "A", "C"], [1])
    choose(frame, "Move down")
    assert (titles(), selected_title(frame)) == (["A", "B", "C"], "B")


def test_finished_is_marked_ticked_and_taken_back(open_app: OpenApp, make_book: MakeBook) -> None:
    make_book("A", pages=1, read=1)
    frame = open_app("A")
    tick = command(frame, "Mark as finished reading")
    for finished in (True, False):
        choose(frame, "Mark as finished reading")
        frame.ProcessEvent(wx.MenuEvent(wx.wxEVT_MENU_OPEN))
        assert only_book().finished is finished
        assert tick.IsChecked() is finished
        assert ("finished" in frame.book_list.GetString(0)) is finished


def test_a_mark_that_cannot_be_kept_is_not_passed_in_silence(
    open_app: OpenApp,
    make_book: MakeBook,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("A")
    monkeypatch.setattr(library, "set_finished", lambda _book, _wanted: False)
    choose(open_app("A"), "Mark as finished reading")
    assert "The mark could not be saved." in questions.asked[0]


FREE_UP = "Free up space (remove page images)..."


def test_page_images_go_only_from_a_book_that_is_read(
    open_app: OpenApp, make_book: MakeBook, questions: Questions
) -> None:
    make_book("Done", pages=2, read=2)
    make_book("Half", pages=2, read=1)
    choose(open_app("Half"), FREE_UP)
    questions.answers = [wx.NO, wx.YES]
    choose(open_app("Done"), FREE_UP)
    choose(open_app("Done"), FREE_UP)
    done, half = library.list_books()
    assert (done.has_page_images(), half.has_page_images()) == (False, True)
    choose(open_app("Done"), FREE_UP)
    assert "not fully processed yet" in questions.asked[0]
    assert "to free about 0.0 MB" in questions.asked[1]
    assert questions.asked[3:] == [
        "Removed 0.0 MB.",
        "This book's page images have already been removed.",
    ]


# Processing.


def test_a_new_book_gets_its_reading_options_first(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("New")
    asked = []
    monkeypatch.setattr(
        reading_options, "show", lambda _p, book, before_processing: asked.append(book.title) or "x"
    )
    choose(open_app("New"), "Process or resume")
    assert (asked, runs) == (["New"], [("New", None)])


def test_cancelling_the_reading_options_cancels_the_run(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("New")
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: "")
    choose(open_app("New"), "Process or resume")
    assert runs == []


def test_the_reading_options_can_be_skipped(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("New")
    frame = open_app("New")
    frame.settings["show_reading_options"] = False
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: pytest.fail("asked anyway"))
    choose(frame, "Process or resume")
    assert runs == [("New", None)]


def test_a_book_read_halfway_goes_on_without_asking(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("Half", pages=3, read=1)
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: pytest.fail("asked again"))
    choose(open_app("Half"), "Process or resume")
    assert runs == [("Half", None)]


def test_a_finished_book_is_not_read_again(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], questions: Questions
) -> None:
    make_book("Done", pages=2, read=2)
    choose(open_app("Done"), "Process or resume")
    assert runs == []
    assert "Reprocess pages" in questions.asked[0]


def test_a_book_without_its_images_cannot_go_on(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], questions: Questions
) -> None:
    make_book("Half", pages=2, read=1).delete_page_images()
    choose(open_app("Half"), "Process or resume")
    choose(open_app("Half"), "Reprocess pages...")
    assert runs == []
    assert "import the original file to continue" in questions.asked[0]
    assert "import the original file to reprocess" in questions.asked[1]


@pytest.mark.parametrize("label", ["Process or resume", "Reprocess pages..."])
def test_without_a_key_it_says_where_to_enter_one(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], questions: Questions, label: str
) -> None:
    make_book("Half", pages=2, read=1)
    frame = open_app("Half")
    frame.settings["gemini_api_keys"] = []
    choose(frame, label)
    assert runs == []
    assert "Enter an API key in Settings" in questions.asked[0]


@pytest.mark.parametrize("label", ["Process or resume", "Reprocess pages..."])
def test_one_book_at_a_time(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    label: str,
) -> None:
    make_book("New")
    frame = open_app("New")
    monkeypatch.setattr(jobs.registry, "busy_reason", lambda: "Another book is being read.")
    choose(frame, label)
    assert (runs, questions.asked) == ([], ["Another book is being read."])


@pytest.fixture
def reprocess(monkeypatch: pytest.MonkeyPatch) -> Any:
    """The window that asks which pages. Closed at once with the pages it is given."""
    from gui.reprocess_dialog import SCOPE_WHOLE_BOOK

    window = MagicMock()
    window.ShowModal.return_value = wx.ID_OK
    window.scope, window.pages = SCOPE_WHOLE_BOOK, []
    monkeypatch.setattr(OPENS, "ReprocessDialog", MagicMock(return_value=window))
    return window


def test_some_pages_are_read_again_with_the_notes_kept(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], questions: Questions, reprocess: Any
) -> None:
    make_book("A", pages=4, read=3, character_notes="Ann: red hair")
    reprocess.scope, reprocess.pages = "range", [2, 3]
    choose(open_app("A"), "Reprocess pages...")
    assert runs == [("A", [2, 3])]
    book = only_book()
    assert (sorted(book.scripts), book.character_notes) == ([1], "Ann: red hair")
    reprocess.pages = [4]
    choose(open_app("A"), "Reprocess pages...")
    assert len(runs) == 1
    assert "Those pages have not been processed yet" in questions.asked[0]


def test_a_whole_book_is_read_again_from_nothing(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    reprocess: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: "panel")
    make_book("A", pages=2, read=2, character_notes="Ann: red hair", script_style="story")
    choose(open_app("A"), "Reprocess pages...")
    book = only_book()
    assert (book.scripts, book.character_notes, book.script_style) == ({}, "", "")
    assert runs == [("A", None)]


def test_deciding_not_to_reprocess_changes_nothing(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], reprocess: Any
) -> None:
    make_book("A", pages=2, read=2)
    reprocess.ShowModal.return_value = wx.ID_CANCEL
    choose(open_app("A"), "Reprocess pages...")
    assert (len(only_book().scripts), runs) == (2, [])


def test_reprocessing_a_book_that_was_never_read_is_processing_it(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: "panel")
    make_book("A")
    choose(open_app("A"), "Reprocess pages...")
    assert runs == [("A", None)]


def test_another_style_means_reading_the_book_again(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("A", pages=2, read=2)

    def to_a_story(_parent: Any, book: Any) -> str:
        book.scripts, book.script_style = {1: "Once"}, "story"
        book.save()
        return "story"

    monkeypatch.setattr(reading_options, "show", to_a_story)
    choose(open_app("A"), "Reading options for this book...")
    assert runs == [("A", None)]
    choose(open_app("A"), "Reading options for this book...")
    assert len(runs) == 1


# Reading.


def test_a_book_that_is_not_read_yet_can_be_processed_first(
    open_app: OpenApp,
    make_book: MakeBook,
    readers: list[str],
    runs: list[Any],
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: "panel")
    make_book("A")
    questions.answers = [wx.NO, wx.YES]
    choose(open_app("A"), "Read")
    assert runs == []
    choose(open_app("A"), "Read")
    assert (readers, runs) == ([], [("A", None)])


@pytest.mark.parametrize(
    ("chosen", "read", "processed"),
    [(wx.ID_YES, ["A"], []), (wx.ID_NO, [], [("A", None)]), (wx.ID_CANCEL, [], [])],
)
def test_half_a_book_can_be_read_or_finished(
    open_app: OpenApp,
    make_book: MakeBook,
    readers: list[str],
    runs: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    chosen: int,
    read: list[str],
    processed: list[Any],
) -> None:
    make_book("A", pages=2, read=1)
    dialog = answers_with(monkeypatch, "MessageDialog", chosen)
    choose(open_app("A"), "Read")
    assert (readers, runs) == (read, processed)
    dialog.SetYesNoCancelLabels.assert_called_once_with("&Read now", "Resume &processing", "Cancel")


# Importing.


@pytest.fixture
def at_once(keep: Keep, monkeypatch: pytest.MonkeyPatch) -> None:
    """The import works on a thread behind a progress window; here it runs at once, unseen.

    After keep, which stops every thread.
    """
    monkeypatch.setattr(threading.Thread, "start", lambda thread: thread.run())
    monkeypatch.setattr(wx, "ProgressDialog", MagicMock())


@pytest.fixture
def make_folder(tmp_path: Path) -> Callable[..., str]:
    def make(name: str, pages: int = 2) -> str:
        folder = tmp_path / "comics" / name
        folder.mkdir(parents=True)
        for number in range(pages):
            Image.new("RGB", (60, 90), "white").save(folder / f"{number}.png")
        return str(folder)

    return make


@pytest.mark.usefixtures("at_once")
def test_an_import_puts_the_book_in_the_library_and_offers_to_process_it(
    open_app: OpenApp,
    questions: Questions,
    runs: list[Any],
    make_folder: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: "panel")
    answers_with(monkeypatch, "DirDialog", wx.ID_OK, GetPaths=[make_folder("Harbour Lights")])
    questions.answers = [wx.YES]
    frame = open_app()
    choose(frame, "Import folder of images...")
    book = only_book()
    assert (book.title, book.page_count, book.source_kind) == ("Harbour Lights", 2, "folder")
    assert questions.asked[0].startswith("Imported 2 pages. Process the book now?")
    assert runs == [("Harbour Lights", None)]
    choose(frame, "Import folder of images...")
    assert "already in your library" in questions.asked[1]


@pytest.mark.usefixtures("at_once")
def test_several_imports_are_reported_once(
    open_app: OpenApp,
    questions: Questions,
    make_folder: Callable[..., str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archives = [shutil.make_archive(str(tmp_path / n), "zip", make_folder(n)) for n in "123"]
    (tmp_path / "4.cbz").write_bytes(b"not a zip")
    dialog = answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPaths=archives[:2])
    frame = open_app()
    choose(frame, "Import archive or PDF...")
    dialog.GetPaths.return_value = [*archives[1:], str(tmp_path / "4.cbz")]
    choose(frame, "Import archive or PDF...")
    assert questions.asked[0].startswith("Imported 2 books.")
    assert questions.asked[1].startswith(
        "Imported 1 book.\n1 was already in your library.\n1 could not be imported:\n  4 ("
    )


@pytest.mark.usefixtures("at_once")
def test_archives_and_loose_images_are_named_after_where_they_are_from(
    open_app: OpenApp,
    questions: Questions,
    make_folder: Callable[..., str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = make_folder("Loose pages")
    archive = shutil.make_archive(str(tmp_path / "Volume 1"), "zip", folder)
    frame = open_app()
    dialog = answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPaths=[archive])
    choose(frame, "Import archive or PDF...")
    dialog.GetPaths.return_value = [str(Path(folder) / "1.png"), str(Path(folder) / "0.png")]
    choose(frame, "Import image files...")
    assert [(book.title, book.source_kind, book.page_count) for book in library.list_books()] == [
        ("Loose pages", "images", 2),
        ("Volume 1", "book", 2),
    ]
    assert library.list_books()[0].source.split("|")[0].endswith("0.png")


@pytest.mark.usefixtures("at_once")
def test_an_import_that_fails_says_why(
    open_app: OpenApp,
    questions: Questions,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "broken.cbz").write_bytes(b"not a zip")
    answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPaths=[str(tmp_path / "broken.cbz")])
    choose(open_app(), "Import archive or PDF...")
    assert questions.asked[0].startswith("Import failed: ")


@pytest.mark.parametrize(
    ("label", "dialog"),
    [
        ("Import archive or PDF...", "FileDialog"),
        ("Import image files...", "FileDialog"),
        ("Import folder of images...", "DirDialog"),
    ],
)
def test_deciding_not_to_import(
    open_app: OpenApp,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    label: str,
    dialog: str,
) -> None:
    answers_with(monkeypatch, dialog, wx.ID_CANCEL, GetPaths=["C:/x.cbz"])
    choose(open_app(), label)
    assert (titles(), questions.asked) == ([], [])


# The character bank and Settings.


def test_a_book_without_a_series_is_asked_for_one(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("Harbour Lights v1")
    chosen = iter(["", "Harbour Lights"])
    shown: list[str] = []

    def bank(_parent: Any, name: str) -> MagicMock:
        shown.append(name)
        return MagicMock()

    monkeypatch.setattr(character_bank, "choose_series", lambda _parent, _book: next(chosen))
    monkeypatch.setattr(character_bank, "CharactersDialog", bank)
    for _ in range(3):
        choose(open_app("Harbour Lights v1"), "Character bank for this series...")
    assert only_book().series == "Harbour Lights"
    assert shown == ["Harbour Lights"] * 2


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
    assert frame.books[0].series == "Harbour Lights"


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


# The context menu.


def context_menu(frame: Any, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, bool]]:
    """What the context menu offers, and whether it can be chosen."""
    shown: list[tuple[str, bool]] = []

    def pop_up(_list: Any, menu: Any) -> None:
        shown.extend(
            (item.GetItemLabelText(), item.IsEnabled())
            for item in menu.GetMenuItems()
            if not item.IsSeparator()
        )

    monkeypatch.setattr(wx.ListBox, "PopupMenu", pop_up)
    frame.book_list.ProcessEvent(wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU))
    return shown


def test_the_context_menu_fits_what_is_selected(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("Done", pages=1, read=1)
    make_book("Half", pages=2, read=1)
    make_book("New")
    rest = [
        "Reading options...",
        "Character bank for this series...",
        "Reprocess pages...",
        "Export",
        "Move up",
        "Move down",
        "Mark as finished reading",
        "Rename...",
        "Delete...",
    ]
    done = context_menu(open_app("Done"), monkeypatch)
    assert [label for label, _ in done] == ["Read", *rest]
    half = context_menu(open_app("Half"), monkeypatch)
    assert [label for label, _ in half] == ["Read", "Resume processing", *rest]
    new = context_menu(open_app("New"), monkeypatch)
    assert new[:2] == [("Read", False), ("Process", True)]
    several = context_menu(open_app("Done", "New"), monkeypatch)
    assert several == [("Delete these 2 items...", True)]
    assert context_menu(open_app(), monkeypatch) == []


# Help.


def test_help_opens_the_right_pages(
    open_app: OpenApp, questions: Questions, pages_on_the_web: list[str]
) -> None:
    frame = open_app()
    choose(frame, "Visit project page on GitHub")
    choose(frame, "Report a problem")
    assert pages_on_the_web[0].startswith("https://github.com/")
    assert pages_on_the_web[1] == pages_on_the_web[0] + "/issues"
    choose(frame, f"About {config.APP_NAME}")
    assert f"Version {config.APP_VERSION}" in questions.asked[0]


def test_the_manual_opens_in_the_browser_when_there_is_no_view_for_it(
    open_app: OpenApp,
    questions: Questions,
    pages_on_the_web: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shown: list[str] = []
    works = iter([True, False])

    def view(_parent: Any, title: str, _html: str, _name: str) -> bool:
        shown.append(title)
        return next(works)

    monkeypatch.setattr(OPENS, "show_html_view", view)
    frame = open_app()
    choose(frame, "User manual")
    assert (shown, pages_on_the_web) == ([f"{config.APP_NAME} - User Manual"], [])
    choose(frame, "User manual")
    assert pages_on_the_web[0].startswith("file:///")
    assert "<h1>" in (config.data_dir() / "manual.html").read_text(encoding="utf-8")
    assert "opened in your web browser instead" in questions.asked[0]


# Closing, and updates.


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


UPDATE = updates.Update("9.9.9", "Better.", "https://example.com/new", [])


@pytest.fixture
def offer(open_app: OpenApp, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Any]:
    """Starts the app while there is an update, and answers the window about it."""

    def start(answer: int, dismissed: bool = False, **settings: Any) -> Any:
        app_settings.save({**app_settings.load(), "check_updates_on_start": True, **settings})  # type: ignore[typeddict-item]
        window = MagicMock()
        window.ShowModal.return_value = answer
        window.dismissed.return_value = dismissed
        monkeypatch.setattr(OPENS, "UpdateDialog", MagicMock(return_value=window))
        monkeypatch.setattr(OPENS, "UpdateDownloadWindow", MagicMock())
        monkeypatch.setattr(updates, "check_for_update", lambda _v, include_betas: UPDATE)
        monkeypatch.setattr(threading.Thread, "start", lambda thread: thread.run())
        monkeypatch.setattr(wx, "CallAfter", lambda function, *rest: function(*rest))
        return open_app()

    return start


def test_an_update_can_be_looked_at_installed_or_put_off(
    offer: Callable[..., Any], pages_on_the_web: list[str]
) -> None:
    offer(wx.ID_NO)
    assert OPENS.UpdateDialog.call_count == 1  # type: ignore[attr-defined]
    assert pages_on_the_web == []
    offer(wx.ID_YES)
    assert pages_on_the_web == ["https://example.com/new"]
    assert OPENS.UpdateDownloadWindow.call_count == 0  # type: ignore[attr-defined]
    offer(wx.ID_OK)
    assert OPENS.UpdateDownloadWindow.call_count == 1  # type: ignore[attr-defined]


def test_a_version_the_reader_does_not_want_is_not_offered_again(
    offer: Callable[..., Any],
) -> None:
    offer(wx.ID_NO, dismissed=True)
    assert app_settings.load()["dismissed_update_version"] == "9.9.9"
    offer(wx.ID_NO)
    assert OPENS.UpdateDialog.call_count == 0  # type: ignore[attr-defined]


def test_an_update_waits_for_the_book_that_is_read(
    offer: Callable[..., Any], questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(jobs.registry, "is_busy", lambda: True)
    offer(wx.ID_OK)
    assert OPENS.UpdateDownloadWindow.call_count == 0  # type: ignore[attr-defined]
    assert "let it finish first" in questions.asked[0]


def test_a_new_reader_is_told_where_to_begin(
    keep: Keep, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wx, "CallAfter", lambda function, *rest: function(*rest))
    keep(main_frame.MainFrame())
    assert questions.asked == []
    app_settings.save({**app_settings.load(), "gemini_api_keys": []})
    keep(main_frame.MainFrame())
    assert questions.asked[0].startswith("Welcome to Accessible Manga Reader.")


def test_closing_the_reading_window_marks_the_book_and_can_open_it(
    open_app: OpenApp, make_book: MakeBook, readers: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Processing goes on beside the library, which hears when it is done."""
    make_book("A", pages=2, read=1)
    finish: list[Callable[..., None]] = []

    def start(_parent: Any, _book: Any, _settings: Any, on_finished: Any) -> bool:
        finish.append(on_finished)
        return True

    monkeypatch.setattr(OPENS, "start_processing", start)
    frame = open_app("A")
    choose(frame, "Process or resume")
    finish[0](None, False)
    assert readers == []
    finish[0](None, True)
    assert readers == ["A"]
