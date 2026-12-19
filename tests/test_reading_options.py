from typing import Any

import pytest
import wx

from core import series
from gui import bank, reading_options

from .conftest import Keep, MakeBook, Questions, books_on_disk, click, find, inside

DIARY = "Riverside Diary"
TOLD = "How this book is told"
PANELS, STORY = {"script_style": "panel"}, {"script_style": "story"}


def test_a_new_volume_opens_with_what_its_series_settled(keep: Keep, make_book: MakeBook) -> None:
    record = series.blank_series(DIARY)
    series.remember_options(
        record, script_style="story", use_character_bank=False, user_instructions="Skip the ads."
    )
    series.save_series(record)
    dialog = keep(
        reading_options.ReadingOptionsDialog(
            None, make_book("Riverside Diary v2", series=DIARY), PANELS
        )
    )
    assert dialog.chosen_style == "story"
    assert dialog.chosen_series == DIARY
    assert dialog.chosen_instructions == "Skip the ads."


@pytest.mark.parametrize(
    ("book", "expected"),
    [
        ({}, "story"),
        ({"series": DIARY}, "panel"),
        ({"read": 1, "script_style": "panel"}, "panel"),
    ],
)
def test_a_new_book_opens_with_the_style_from_settings(
    keep: Keep, make_book: MakeBook, book: dict[str, Any], expected: str
) -> None:
    """Unless its series or the book itself says otherwise."""
    record = series.blank_series(DIARY)
    series.remember_options(
        record, script_style="panel", use_character_bank=False, user_instructions=""
    )
    series.save_series(record)
    dialog = keep(reading_options.ReadingOptionsDialog(None, make_book("01", **book), STORY))
    assert dialog.chosen_style == expected


def test_what_the_reader_chose_is_kept_with_the_book_and_the_series(
    keep: Keep, make_book: MakeBook
) -> None:
    book = make_book("Volume 1")
    dialog = keep(reading_options.ReadingOptionsDialog(None, book, PANELS))
    dialog.style.SetSelection(reading_options.STYLES.index("story"))
    dialog.series_name.SetValue(DIARY)
    dialog.use_bank.SetValue(True)
    dialog.instructions.SetValue("Call the dog Rex.")
    reading_options.apply_choices(dialog, book)
    saved = books_on_disk()[0]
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
    remembered = series.load_series(DIARY)["options"]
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
    dialog = keep(reading_options.ReadingOptionsDialog(None, make_book("01"), PANELS))
    dialog.series_name.SetValue(name)
    dialog.use_bank.SetValue(True)
    click(dialog, "Save")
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
    saved: Any = books_on_disk()[0]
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


@pytest.mark.parametrize(("result", "style"), [(wx.ID_OK, "story"), (wx.ID_CANCEL, "")])
def test_cancel_changes_nothing(
    keep: Keep, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch, result: int, style: str
) -> None:
    def choose(dialog: Any) -> int:
        find(dialog, TOLD).SetSelection(1)
        find(dialog, "Series:").SetValue(DIARY)
        return result

    monkeypatch.setattr(reading_options.ReadingOptionsDialog, "ShowModal", choose)
    book = make_book("Volume 1")
    assert reading_options.show(None, book, PANELS, before_processing=True) is bool(style)
    (saved,) = books_on_disk()
    assert (saved.script_style, saved.series) == ((style, DIARY) if style else ("", ""))


def test_a_series_that_is_picked_brings_its_choices_along(
    keep: Keep, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = series.blank_series(DIARY)
    series.set_character(record, "Ann")
    series.remember_options(
        record, script_style="story", use_character_bank=False, user_instructions="Skip the ads."
    )
    series.save_series(record)
    names = iter(["", DIARY])
    monkeypatch.setattr(bank, "choose_series", lambda *_: next(names))
    dialog = keep(reading_options.ReadingOptionsDialog(None, make_book("01"), PANELS))
    for _ in range(2):
        click(dialog, "Choose from saved series")
    assert find(dialog, "Series:").GetValue() == DIARY
    assert find(dialog, TOLD).GetSelection() == 1
    assert not find(dialog, "Use and update the character bank").GetValue()
    assert find(dialog, "Instructions for the AI").GetValue() == "Skip the ads."
    assert any("has 1 saved character" in control.GetLabel() for control in inside(dialog))


def test_a_series_that_is_picked_changes_nothing_that_is_settled(
    keep: Keep, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = series.blank_series(DIARY)
    series.remember_options(
        record, script_style="story", use_character_bank=True, user_instructions="Skip the ads."
    )
    series.save_series(record)
    monkeypatch.setattr(bank, "choose_series", lambda *_: DIARY)
    read = make_book("01", read=1, script_style="panel", user_instructions="Call the dog Rex.")
    dialog = keep(reading_options.ReadingOptionsDialog(None, read, PANELS))
    click(dialog, "Choose from saved series")
    assert find(dialog, TOLD).GetSelection() == 0
    assert find(dialog, "Instructions for the AI").GetValue() == "Call the dog Rex."


def test_keeping_the_old_style_keeps_the_rest_of_what_was_chosen(
    keep: Keep, make_book: MakeBook, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    def choose(dialog: Any) -> int:
        find(dialog, TOLD).SetSelection(1)
        find(dialog, "Instructions for the AI").SetValue("Call the dog Rex.")
        return int(wx.ID_OK)

    monkeypatch.setattr(reading_options.ReadingOptionsDialog, "ShowModal", choose)
    questions.answers = [wx.NO]
    assert reading_options.show(None, make_book("A", read=2, script_style="panel"), STORY)
    (saved,) = books_on_disk()
    assert (saved.script_style, saved.processed_count()) == ("panel", 2)
    assert saved.user_instructions == "Call the dog Rex."


PAGES = "Pages to read"


@pytest.mark.parametrize(
    ("typed", "left_out", "again"),
    [("2-3", [1, 4], "2-3"), ("1,3-4", [2], "1,3-4"), (" ", [], "1-4"), ("1-4", [], "1-4")],
)
def test_pages_can_be_left_out_before_anything_is_read(
    keep: Keep,
    make_book: MakeBook,
    ended: list[int],
    typed: str,
    left_out: list[int],
    again: str,
) -> None:
    """Adverts, and what the writer says about the story at the end of an issue."""
    book = make_book("01", pages=4)
    dialog = keep(reading_options.ReadingOptionsDialog(None, book, PANELS))
    assert find(dialog, PAGES).GetValue() == "1-4"
    find(dialog, PAGES).SetValue(typed)
    click(dialog, "Save")
    assert ended == [wx.ID_OK]
    reading_options.apply_choices(dialog, book)
    (saved,) = books_on_disk()
    assert saved.left_out == left_out
    dialog = keep(reading_options.ReadingOptionsDialog(None, saved, PANELS))
    assert find(dialog, PAGES).GetValue() == again


@pytest.mark.parametrize("typed", ["2-9", "0", "the first"])
def test_pages_the_book_does_not_have_are_told(
    keep: Keep, make_book: MakeBook, questions: Questions, ended: list[int], typed: str
) -> None:
    dialog = keep(reading_options.ReadingOptionsDialog(None, make_book("01", pages=4), PANELS))
    find(dialog, PAGES).SetValue(typed)
    click(dialog, "Save")
    assert ended == []
    (said,) = questions.asked
    assert said.startswith(f"There are no pages {typed} in this book. They go from 1 to 4.")
