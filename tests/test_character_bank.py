import pytest
import wx

from core import library, series
from gui import character_bank

from .conftest import Keep, MakeBook, Questions

DIARY, LIGHTS = "Riverside Diary", "Harbour Lights"


@pytest.fixture
def saved_series(app_data: object) -> None:
    for name in (DIARY, LIGHTS):
        series.save_series(series.blank_series(name))


def test_a_suggestion_that_is_already_saved_is_selected(keep: Keep, saved_series: None) -> None:
    """Otherwise another spelling of the name would start a second bank."""
    dialog = keep(character_bank.ChooseSeriesDialog(None, "riverside diary!"))
    assert dialog.choices.GetStringSelection() == DIARY
    assert dialog.typed.GetValue() == ""


@pytest.mark.parametrize(
    ("selected", "typed", "chosen"),
    [(LIGHTS, "", LIGHTS), ("", "Something New", "Something New"), (LIGHTS, "Other", "Other")],
)
def test_a_series_is_picked_from_the_list_or_typed(
    keep: Keep, saved_series: None, ended: list[int], selected: str, typed: str, chosen: str
) -> None:
    dialog = keep(character_bank.ChooseSeriesDialog(None))
    if selected:
        dialog.choices.SetStringSelection(selected)
    dialog.typed.SetValue(typed)
    dialog.on_ok(None)
    assert (dialog.series_name, ended) == (chosen, [wx.ID_OK])


def test_choosing_nothing_is_explained(
    keep: Keep, saved_series: None, questions: Questions, ended: list[int]
) -> None:
    keep(character_bank.ChooseSeriesDialog(None)).on_ok(None)
    assert (questions.asked, ended) == (["Choose a series or type a name."], [])


def test_books_are_ticked_off_per_series(keep: Keep, make_book: MakeBook, ended: list[int]) -> None:
    make_book("A", series=DIARY)
    make_book("B", series=LIGHTS)
    make_book("C")
    make_book("D", series=LIGHTS)
    dialog = keep(character_bank.BooksDialog(None, DIARY))
    assert list(dialog.list.GetStrings()) == [
        "A",
        "B, in Harbour Lights",
        "C",
        "D, in Harbour Lights",
    ]
    assert list(dialog.list.GetCheckedItems()) == [0]
    dialog.list.SetCheckedItems([1, 2])
    dialog.on_ok(None)
    # A was unticked, B and C were ticked, D belongs elsewhere and was left alone.
    assert [book.series for book in library.list_books()] == ["", DIARY, DIARY, LIGHTS]


def test_only_a_close_button_still_answers_escape(keep: Keep, app_data: object) -> None:
    record = series.blank_series(DIARY)
    series.set_character(record, "Ann", "Red hair.")
    dialog = keep(character_bank.PicturesDialog(None, record, "Ann"))
    assert dialog.GetEscapeId() == wx.ID_OK
