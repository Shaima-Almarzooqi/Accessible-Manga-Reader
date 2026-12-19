from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx

from core import jobs
from gui import bank as bank_windows
from gui import reading_options
from gui.library import reading
from gui.processing import window as processing_window
from gui.reprocess_dialog import ReprocessDialog
from tests.conftest import MakeBook, Questions, answers_with, choose, find

from .conftest import OpenApp, only_book

# Places in the choice of pages to reprocess.
A_RANGE, THE_WHOLE_BOOK = 1, 2


def test_a_new_book_gets_its_reading_options_first(
    open_app: OpenApp,
    make_book: MakeBook,
    runs: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_book("New")
    asked = []

    def show(_parent: Any, book: Any, _settings: Any, before_processing: bool) -> str:
        asked.append((book.title, before_processing))
        return "panel"

    monkeypatch.setattr(reading_options, "show", show)
    choose(open_app("New"), "Process or resume")
    assert (asked, runs) == ([("New", True)], [("New", None)])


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
    """Answers the window that asks which pages: all of them, unless the test says otherwise."""
    answer = MagicMock(result=wx.ID_OK, scope=THE_WHOLE_BOOK, pages=[])

    def show(dialog: Any) -> int:
        find(dialog, "Pages to reprocess").SetSelection(answer.scope)
        dialog.pages = answer.pages
        return int(answer.result)

    monkeypatch.setattr(ReprocessDialog, "ShowModal", show)
    return answer


def test_some_pages_are_read_again_with_the_notes_kept(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], questions: Questions, reprocess: Any
) -> None:
    make_book("A", pages=4, read=3, character_notes="Ann: red hair")
    reprocess.scope, reprocess.pages = A_RANGE, [2, 3]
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
    assert (book.scripts, book.character_notes, book.script_style) == ({}, "", "story")
    assert runs == [("A", None)]


def test_deciding_not_to_reprocess_changes_nothing(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], reprocess: Any
) -> None:
    make_book("A", pages=2, read=2)
    reprocess.result = wx.ID_CANCEL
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

    def to_a_story(_parent: Any, book: Any, _settings: Any) -> str:
        """Not called as before_processing: the same questions are not asked twice."""
        book.scripts, book.script_style = {}, "story"
        book.save()
        return "story"

    monkeypatch.setattr(reading_options, "show", to_a_story)
    choose(open_app("A"), "Reading options for this book...")
    assert runs == [("A", None)]
    choose(open_app("A"), "Reading options for this book...")
    assert len(runs) == 1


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


def test_closing_the_reading_window_marks_the_book_and_can_open_it(
    open_app: OpenApp, make_book: MakeBook, readers: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Processing goes on beside the library, which hears when it is done."""
    make_book("A", pages=2, read=1)
    finish: list[Callable[[bool], None]] = []

    def start(_parent: Any, _book: Any, _settings: Any, _pages: Any, on_closed: Any) -> bool:
        finish.append(on_closed)
        return True

    monkeypatch.setattr(reading, "start_processing", start)
    frame = open_app("A")
    choose(frame, "Process or resume")
    finish[0](False)
    assert readers == []
    finish[0](True)
    assert readers == ["A"]


def test_a_book_without_a_series_is_asked_for_one(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("Harbour Lights v1")
    chosen = iter(["", "Harbour Lights"])
    shown: list[str] = []

    monkeypatch.setattr(bank_windows, "choose_series", lambda _parent, _book: next(chosen))
    monkeypatch.setattr(bank_windows, "edit_characters", lambda _parent, name: shown.append(name))
    for _ in range(3):
        choose(open_app("Harbour Lights v1"), "Character bank for this series...")
    assert only_book().series == "Harbour Lights"
    assert shown == ["Harbour Lights"] * 2


def test_a_book_that_is_read_does_not_get_a_series_meanwhile(
    open_app: OpenApp, make_book: MakeBook, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run has the book open and would take the series away again."""
    monkeypatch.setattr(bank_windows, "choose_series", lambda *_: pytest.fail("asked anyway"))
    jobs.registry.start(make_book("A"))
    try:
        choose(open_app("A"), "Character bank for this series...")
    finally:
        jobs.registry.finish()
    assert "is being processed right now" in questions.asked[0]


def test_the_library_knows_where_the_reader_stopped(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The list holds books of its own, and one opened again would start at the old place."""
    monkeypatch.setattr(wx.TopLevelWindow, "Show", lambda _window: True)
    make_book("A", pages=3, read=3)
    frame = open_app("A")
    choose(frame, "Read")
    (reader,) = [child for child in frame.GetChildren() if isinstance(child, wx.Frame)]
    choose(reader, "Next")
    reader.Close()
    assert frame.book_list.books[0].last_page == 2


def test_changing_the_options_of_an_unread_book_does_not_start_reading_it(
    open_app: OpenApp, make_book: MakeBook, runs: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("A", script_style="panel")

    def to_a_story(_parent: Any, book: Any, _settings: Any, before_processing: bool = False) -> str:
        book.script_style = "story"
        book.save()
        return "story"

    monkeypatch.setattr(reading_options, "show", to_a_story)
    choose(open_app("A"), "Reading options for this book...")
    assert runs == []


def test_the_library_shows_that_the_reader_has_pages_read_again(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    def all_pages(dialog: Any) -> int:
        find(dialog, "Pages to reprocess").SetSelection(THE_WHOLE_BOOK)
        return int(wx.ID_OK)

    monkeypatch.setattr(wx.TopLevelWindow, "Show", lambda _window: True)
    monkeypatch.setattr(processing_window, "ProcessingWindow", MagicMock())
    monkeypatch.setattr(ReprocessDialog, "ShowModal", all_pages)
    make_book("A", pages=3, read=3)
    frame = open_app("A")
    choose(frame, "Read")
    (reader,) = [child for child in frame.GetChildren() if isinstance(child, wx.Frame)]
    try:
        choose(reader, "Reprocess pages...")
        assert "being processed now" in frame.book_list.GetString(0)
    finally:
        jobs.registry.finish()


def test_a_book_that_is_to_be_read_again_can_still_be_read(
    open_app: OpenApp, make_book: MakeBook, readers: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    book = make_book("A", pages=2, read=2)
    book.start_over()
    answers_with(monkeypatch, "MessageDialog", wx.ID_YES)
    choose(open_app("A"), "Read")
    assert readers == ["A"]
