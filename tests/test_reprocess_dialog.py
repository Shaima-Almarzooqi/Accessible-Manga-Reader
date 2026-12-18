"""The window that asks which pages to read again."""

from typing import Any

import pytest
import wx

from gui.reprocess_dialog import SCOPE_RANGE, SCOPE_WHOLE_BOOK, ReprocessDialog

from .conftest import Keep, MakeBook, Questions, click, find

THIS, RANGE, WHOLE = range(3)


@pytest.fixture
def dialog(keep: Keep, make_book: MakeBook) -> Any:
    return keep(ReprocessDialog(None, make_book("Harbour Lights", pages=9, read=5), 4))


def pick(dialog: Any, place: int) -> None:
    box = find(dialog, "Pages to reprocess")
    box.SetSelection(place)
    box.ProcessEvent(wx.CommandEvent(wx.wxEVT_RADIOBOX, box.GetId()))


def ends(dialog: Any) -> list[Any]:
    return [find(dialog, label) for label in ("From page:", "To page:")]


def type_in(end: Any, number: int) -> None:
    end.SetValue(number)
    end.ProcessEvent(wx.SpinEvent(wx.wxEVT_SPINCTRL, end.GetId()))


def test_it_proposes_the_page_that_is_open(dialog: Any, ended: list[int]) -> None:
    box = find(dialog, "Pages to reprocess")
    labels = [box.GetString(place) for place in range(box.GetCount())]
    assert [wx.Control.RemoveMnemonics(label) for label in labels] == [
        "This page (page 4)",
        "A page range",
        "The whole book",
    ]
    click(dialog, "Reprocess")
    assert (dialog.scope, dialog.pages, ended) == (SCOPE_RANGE, [4], [wx.ID_OK])


def test_the_numbers_say_what_is_chosen(dialog: Any) -> None:
    """They are read out with Tab whatever is chosen, so they never say something else."""
    seen = []
    for place in (THIS, WHOLE, THIS):
        pick(dialog, place)
        seen.append([end.GetValue() for end in ends(dialog)])
        assert find(dialog, "Pages to reprocess").GetSelection() == place
    assert seen == [[4, 4], [1, 9], [4, 4]]


@pytest.mark.parametrize(
    ("first", "last", "pages"), [(2, 4, [2, 3, 4]), (6, 4, [4, 5, 6]), (9, 9, [9])]
)
def test_typing_a_number_means_a_range(
    dialog: Any, ended: list[int], first: int, last: int, pages: list[int]
) -> None:
    for end, number in zip(ends(dialog), (first, last), strict=True):
        type_in(end, number)
    assert find(dialog, "Pages to reprocess").GetSelection() == RANGE
    click(dialog, "Reprocess")
    assert (dialog.scope, dialog.pages, ended) == (SCOPE_RANGE, pages, [wx.ID_OK])


def test_the_whole_book_asks_once_more(dialog: Any, questions: Questions, ended: list[int]) -> None:
    pick(dialog, WHOLE)
    questions.answers = [wx.NO, wx.YES]
    click(dialog, "Reprocess")
    assert ended == []
    click(dialog, "Reprocess")
    assert (dialog.scope, ended) == (SCOPE_WHOLE_BOOK, [wx.ID_OK])
    assert questions.asked[0] == "Reprocess the whole book? This replaces all 5 processed pages."
