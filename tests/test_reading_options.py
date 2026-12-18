from typing import Any

import pytest
import wx

from core import library, series
from gui import reading_options

from .conftest import Keep, MakeBook, Questions

DIARY = "Riverside Diary"


def test_a_new_volume_opens_with_what_its_series_settled(keep: Keep, make_book: MakeBook) -> None:
    record = series.blank_series(DIARY)
    series.remember_options(
        record, script_style="story", use_character_bank=False, user_instructions="Skip the ads."
    )
    series.save_series(record)
    dialog = keep(
        reading_options.ReadingOptionsDialog(None, make_book("Riverside Diary v2", series=DIARY))
    )
    assert dialog.chosen_style == "story"
    assert dialog.chosen_series == DIARY
    assert dialog.chosen_instructions == "Skip the ads."


def test_what_the_reader_chose_is_kept_with_the_book_and_the_series(
    keep: Keep, make_book: MakeBook
) -> None:
    book = make_book("Volume 1")
    dialog = keep(reading_options.ReadingOptionsDialog(None, book))
    dialog.style.SetSelection(reading_options.STYLES.index("story"))
    dialog.series_name.SetValue(DIARY)
    dialog.use_bank.SetValue(True)
    dialog.instructions.SetValue("Call the dog Rex.")
    reading_options.apply_choices(dialog, book)
    saved = library.list_books()[0]
    assert (
        saved.script_style,
        saved.series,
        saved.use_character_bank,
        saved.user_instructions,
    ) == (
        "story",
        DIARY,
        True,
        "Call the dog Rex.",
    )
    remembered = series.options_of(series.load_series(DIARY))
    assert remembered["script_style"] == "story"
    assert remembered["user_instructions"] == "Call the dog Rex."


@pytest.mark.parametrize(("name", "closed_with"), [("", []), (DIARY, [wx.ID_OK])])
def test_a_bank_needs_a_series(
    keep: Keep,
    make_book: MakeBook,
    questions: Questions,
    ended: list[int],
    name: str,
    closed_with: list[int],
) -> None:
    dialog = keep(reading_options.ReadingOptionsDialog(None, make_book("01")))
    dialog.series_name.SetValue(name)
    dialog.use_bank.SetValue(True)
    dialog.on_ok(None)
    assert ended == closed_with
    assert questions.asked == ([] if name else ["Enter a series name to use a character bank."])


@pytest.mark.parametrize(
    ("answer", "goes_on", "style", "pages_read"),
    [(wx.YES, True, "story", 0), (wx.NO, True, "panel", 2), (wx.CANCEL, False, "panel", 2)],
)
def test_changing_the_style_of_a_book_already_read_asks_first(
    make_book: MakeBook,
    questions: Questions,
    answer: int,
    goes_on: bool,
    style: str,
    pages_read: int,
) -> None:
    """One book never holds both styles, so a yes means reading it again from page one."""
    book = make_book("Read", pages=2, read=2, script_style="panel")
    questions.answers = [answer]
    assert reading_options.confirm_conversion(None, book, "story") is goes_on
    saved: Any = library.list_books()[0]
    assert (saved.script_style, saved.processed_count()) == (style, pages_read)


def test_the_style_cannot_change_once_the_page_images_are_gone(
    make_book: MakeBook, questions: Questions
) -> None:
    book = make_book("Read", pages=2, read=2, script_style="panel")
    book.delete_page_images()
    questions.answers = [wx.YES]
    assert reading_options.confirm_conversion(None, book, "story") is False
    assert book.processed_count() == 2
    assert "import the original book again" in questions.asked[1]


def test_the_line_about_a_series_counts_what_it_holds(app_data: object) -> None:
    assert "no character bank is used" in reading_options.describe_series("")
    assert "has no saved characters yet" in reading_options.describe_series(DIARY)
    record = series.blank_series(DIARY)
    series.set_character(record, "Ann", "Red hair.")
    series.add_picture(record, "Ann", "ann.png", "red hair", "page 1")
    series.save_series(record)
    described = reading_options.describe_series(DIARY)
    assert described == "Riverside Diary has 1 saved character and 1 reference picture."
