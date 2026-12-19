import pytest
import wx

from core import jobs, library
from tests.conftest import MakeBook, Questions, answers_with, books_on_disk, choose, command

from .conftest import OpenApp, only_book, selected_title, titles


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
    make_book("A", read=1)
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
    monkeypatch.setattr(library.Book, "set_finished", lambda _book, _wanted: False)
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
    done, half = books_on_disk()
    assert (done.has_page_images(), half.has_page_images()) == (False, True)
    choose(open_app("Done"), FREE_UP)
    assert "not fully processed yet" in questions.asked[0]
    assert "to free about 0.0 MB" in questions.asked[1]
    assert questions.asked[3:] == [
        "Removed 0.0 MB.",
        "This book's page images have already been removed.",
    ]


def test_pages_that_were_left_out_are_named_before_their_images_go(
    open_app: OpenApp, make_book: MakeBook, questions: Questions
) -> None:
    """The text of the others is complete, so nothing else would say that these are lost."""
    make_book("A", pages=5, read=3, left_out=[3, 4, 5])
    questions.answers = [wx.NO]
    choose(open_app("A"), FREE_UP)
    assert "2 pages that you left out were never read." in questions.asked[0]


def test_a_name_given_while_the_book_is_read_stays(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("A", pages=2)
    frame = open_app("A")
    running = frame.book_list.books[0]
    frame.book_list.reload(running)
    answers_with(monkeypatch, "TextEntryDialog", wx.ID_OK, GetValue="Another name")
    choose(frame, "Rename...")
    running.store(1, "Panel 1: A door.")
    running.save()
    assert (titles(), only_book().scripts) == (["Another name"], {1: "Panel 1: A door."})
