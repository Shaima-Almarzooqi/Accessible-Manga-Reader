"""The windows of the character bank, used as a reader does: through their lists and buttons."""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import wx
from PIL import Image

from core import jobs, library, series
from gui import bank as bank_windows

from .conftest import Keep, MakeBook, Questions, answers_with, click, find

DIARY, LIGHTS = "Riverside Diary", "Harbour Lights"


@pytest.fixture
def bank(app_data: object) -> series.Series:
    """A series with two people, of whom one has two pictures."""
    record = series.blank_series(DIARY)
    series.set_character(record, "Ann Vale", "Red hair.")
    series.set_character(record, "Bob")
    for name in ("one", "two"):
        Image.new("RGB", (6, 9), "white").save(series.pictures_dir(DIARY) / f"{name}.jpg")
        series.add_picture(record, "Ann Vale", f"{name}.jpg", f"Picture {name}", "page 1")
    series.save_series(record)
    return record


def people() -> list[tuple[str, str]]:
    return [(c["name"], c["description"]) for c in series.load_series(DIARY)["characters"]]


def typing(monkeypatch: pytest.MonkeyPatch, *answers: str | None) -> list[str]:
    """Types these in the windows that ask for a text, None being Cancel. Returns what was there."""
    left, there = list(answers), []

    class Typing:
        def __init__(self, _parent: Any, _question: str, _title: str, text: str = "") -> None:
            there.append(text)
            self.typed = left.pop(0)

        def ShowModal(self) -> int:
            return int(wx.ID_CANCEL if self.typed is None else wx.ID_OK)

        def GetValue(self) -> str:
            return self.typed or ""

        def Destroy(self) -> None: ...

    monkeypatch.setattr(wx, "TextEntryDialog", Typing)
    return there


# The characters of a series.

CHARACTERS = f"Characters in {DIARY}."


@pytest.fixture
def characters(keep: Keep, bank: series.Series) -> Any:
    return keep(bank_windows.CharactersDialog(None, DIARY))


def test_a_character_is_listed_with_what_is_known(characters: Any) -> None:
    assert list(find(characters, CHARACTERS).GetStrings()) == [
        "Ann Vale, described, 2 pictures",
        "Bob, 0 pictures",
    ]


@pytest.mark.parametrize(
    ("typed", "added", "said"),
    [
        ((" Cara ", " Tall. "), [("Cara", "Tall.")], []),
        (("Cara", ""), [("Cara", "")], []),
        (("Cara", None), [], []),
        ((None,), [], []),
        (("  ",), [], []),
        (("Ann", "Again"), [], ["Ann is already in this series."]),
    ],
)
def test_adding_a_character(
    characters: Any,
    ended: list[int],
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    typed: tuple[str | None, ...],
    added: list[tuple[str, str]],
    said: list[str],
) -> None:
    typing(monkeypatch, *typed)
    click(characters, "Add a character")
    if added:
        assert find(characters, CHARACTERS).GetSelection() == 2
    click(characters, "OK")
    assert people() == [("Ann Vale", "Red hair."), ("Bob", ""), *added]
    assert (questions.asked, ended) == (said, [wx.ID_OK])


def test_editing_a_character_starts_from_what_it_is(
    characters: Any, ended: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    there = typing(monkeypatch, "Ann", "")
    click(characters, "Edit the selected character")
    assert there == ["Ann Vale", "Red hair."]
    click(characters, "OK")
    assert people() == [("Ann", ""), ("Bob", "")]
    # What a later book calls her does not undo what was typed.
    assert series.load_series(DIARY)["characters"][0].get("chosen_by_reader") is True


def test_a_character_does_not_get_the_name_of_another(
    characters: Any, ended: list[int], questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With two of one name, the pictures of the one open for the other."""
    find(characters, CHARACTERS).SetSelection(1)
    typing(monkeypatch, "Ann Vale", "Somebody else.")
    click(characters, "Edit the selected character")
    assert questions.asked == ["Ann Vale is already in this series."]
    click(characters, "OK")
    assert people() == [("Ann Vale", "Red hair."), ("Bob", "")]


def test_removing_a_character_asks_first(
    characters: Any, ended: list[int], questions: Questions
) -> None:
    questions.answers = [wx.NO, wx.YES]
    click(characters, "Remove the selected character")
    click(characters, "Remove the selected character")
    assert questions.asked == ["Remove Ann Vale from this series?"] * 2
    assert find(characters, CHARACTERS).GetStringSelection() == "Bob, 0 pictures"
    click(characters, "OK")
    assert people() == [("Bob", "")]


def test_cancel_keeps_everything_as_it_was(
    characters: Any, ended: list[int], questions: Questions
) -> None:
    questions.answers = [wx.YES]
    click(characters, "Remove the selected character")
    click(characters, "Cancel")
    assert (len(people()), ended) == (2, [wx.ID_CANCEL])


@pytest.mark.parametrize("label", ["Edit the selected", "Pictures of", "Remove the selected"])
def test_without_a_selected_character_it_says_so(
    keep: Keep, app_data: object, questions: Questions, label: str
) -> None:
    click(keep(bank_windows.CharactersDialog(None, "Nobody yet")), label)
    assert questions.asked == ["Choose a character from the list first."]


def test_a_bank_that_cannot_be_saved_stays_open(
    characters: Any, ended: list[int], questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_record: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(series, "save_series", refuse)
    click(characters, "OK")
    assert (questions.asked, ended) == (["Could not save: disk full"], [])


# The pictures of a character.


@pytest.fixture
def pictures(keep: Keep, bank: series.Series) -> Any:
    return keep(bank_windows.PicturesDialog(None, bank, "Ann Vale"))


def listed(dialog: Any) -> list[str]:
    return list(find(dialog, "Pictures of Ann Vale.").GetStrings())


def test_the_pictures_open_from_the_characters(
    characters: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    def remove_one(dialog: Any) -> int:
        assert dialog.GetTitle() == "Pictures of Ann Vale"
        series.remove_picture(dialog.record, "Ann Vale", "one.jpg")
        return int(wx.ID_OK)

    monkeypatch.setattr(bank_windows.PicturesDialog, "ShowModal", remove_one)
    click(characters, "Pictures of the selected character")
    assert find(characters, CHARACTERS).GetStringSelection() == "Ann Vale, described, 1 picture"


def test_a_picture_can_be_put_in_front(pictures: Any) -> None:
    assert listed(pictures) == ["Picture one, from page 1", "Picture two, from page 1"]
    find(pictures, "Pictures of Ann Vale.").SetSelection(1)
    click(pictures, "Make it the first one")
    assert listed(pictures) == ["Picture two, from page 1", "Picture one, from page 1"]
    assert find(pictures, "Pictures of Ann Vale.").GetSelection() == 0


def test_removing_a_picture_asks_first(pictures: Any, questions: Questions) -> None:
    questions.answers = [wx.NO, wx.YES]
    click(pictures, "Remove the selected picture")
    click(pictures, "Remove the selected picture")
    assert questions.asked == ["Remove Picture one, from page 1?"] * 2
    assert listed(pictures) == ["Picture two, from page 1"]


@pytest.fixture
def photo(tmp_path: Path) -> Callable[[str], str]:
    def make(name: str) -> str:
        Image.new("RGB", (6, 9), "red").save(tmp_path / name)
        return str(tmp_path / name)

    return make


@pytest.mark.parametrize(
    ("typed", "line"),
    [
        ("With a hat", "With a hat, from your own pictures"),
        ("", "No description, from your own pictures"),
    ],
)
def test_a_picture_is_copied_to_the_bank_under_a_name_of_its_own(
    pictures: Any,
    monkeypatch: pytest.MonkeyPatch,
    photo: Callable[[str], str],
    typed: str,
    line: str,
) -> None:
    answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPath=photo("one.jpg"))
    typing(monkeypatch, typed)
    click(pictures, "Add a picture")
    assert listed(pictures)[-1] == line
    assert find(pictures, "Pictures of Ann Vale.").GetSelection() == 2
    added = pictures.record["characters"][0]["pictures"][-1]["file"]
    assert added != "one.jpg"
    assert (series.pictures_dir(DIARY) / added).exists()


@pytest.mark.parametrize(("picked", "typed"), [(wx.ID_CANCEL, "x"), (wx.ID_OK, None)])
def test_deciding_not_to_add_a_picture(
    pictures: Any,
    monkeypatch: pytest.MonkeyPatch,
    photo: Callable[[str], str],
    picked: int,
    typed: str | None,
) -> None:
    answers_with(monkeypatch, "FileDialog", picked, GetPath=photo("new.jpg"))
    typing(monkeypatch, typed)
    click(pictures, "Add a picture")
    assert len(listed(pictures)) == 2
    assert not (series.pictures_dir(DIARY) / "new.jpg").exists()


def test_a_picture_that_cannot_be_copied_is_not_listed(
    pictures: Any, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPath="C:/nowhere/at-all.jpg")
    typing(monkeypatch, "With a hat")
    click(pictures, "Add a picture")
    assert questions.asked[0].startswith("Could not copy that picture: ")
    assert len(listed(pictures)) == 2


@pytest.mark.parametrize("label", ["Make it the first one", "Remove the selected picture"])
def test_without_a_picture_it_says_so(
    keep: Keep, bank: series.Series, questions: Questions, label: str
) -> None:
    click(keep(bank_windows.PicturesDialog(None, bank, "Bob")), label)
    assert questions.asked == ["Choose a picture from the list first."]


def test_only_a_close_button_still_answers_escape(pictures: Any) -> None:
    assert pictures.GetEscapeId() == wx.ID_OK


def test_enter_in_a_list_presses_ok(pictures: Any, characters: Any) -> None:
    """What wxWidgets does with the default button."""
    assert [dialog.GetDefaultItem().GetId() for dialog in (pictures, characters)] == [wx.ID_OK] * 2


# Which series a book belongs to.


@pytest.fixture
def two_series(app_data: object) -> None:
    for name in (DIARY, LIGHTS):
        series.save_series(series.blank_series(name))


def test_a_suggestion_that_is_already_saved_is_selected(keep: Keep, two_series: None) -> None:
    """Otherwise another spelling of the name would start a second bank."""
    dialog = keep(bank_windows.ChooseSeriesDialog(None, "riverside diary!"))
    assert find(dialog, "Series this book").GetStringSelection() == DIARY
    assert find(dialog, "Or type a new").GetValue() == ""


@pytest.mark.parametrize("enter", [True, False])
@pytest.mark.parametrize(
    ("selected", "typed", "chosen"),
    [(LIGHTS, "", LIGHTS), ("", "Something New", "Something New"), (LIGHTS, "Other", "Other")],
)
def test_a_series_is_picked_from_the_list_or_typed(
    keep: Keep,
    two_series: None,
    ended: list[int],
    monkeypatch: pytest.MonkeyPatch,
    selected: str,
    typed: str,
    chosen: str,
    enter: bool,
) -> None:
    dialog = keep(bank_windows.ChooseSeriesDialog(None))
    if selected:
        find(dialog, "Series this book").SetStringSelection(selected)
    find(dialog, "Or type a new").SetValue(typed)
    if enter:
        monkeypatch.setattr(wx.Window, "FindFocus", lambda: find(dialog, "Series this book"))
        event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
        event.SetKeyCode(wx.WXK_RETURN)
        dialog.ProcessEvent(event)
    else:
        click(dialog, "OK")
    assert (dialog.series_name, ended) == (chosen, [wx.ID_OK])


def test_choosing_nothing_is_explained(
    keep: Keep, two_series: None, questions: Questions, ended: list[int]
) -> None:
    click(keep(bank_windows.ChooseSeriesDialog(None)), "OK")
    assert (questions.asked, ended) == (["Choose a series or type a name."], [])


@pytest.mark.parametrize(("result", "chosen"), [(wx.ID_OK, DIARY), (wx.ID_CANCEL, "")])
def test_the_series_of_a_book_is_proposed(
    keep: Keep,
    two_series: None,
    make_book: MakeBook,
    monkeypatch: pytest.MonkeyPatch,
    result: int,
    chosen: str,
) -> None:
    def accept(dialog: Any) -> int:
        dialog.series_name = find(dialog, "Series this book").GetStringSelection()
        return result

    monkeypatch.setattr(bank_windows.ChooseSeriesDialog, "ShowModal", accept)
    assert bank_windows.choose_series(None, make_book(f"{DIARY} v2")) == chosen


# The books of a series.


def test_books_are_ticked_off_per_series(keep: Keep, make_book: MakeBook, ended: list[int]) -> None:
    make_book("A", series=DIARY)
    make_book("B", series=LIGHTS)
    make_book("C")
    make_book("D", series=LIGHTS)
    dialog = keep(bank_windows.BooksDialog(None, DIARY))
    books = find(dialog, f"Books in {DIARY}:")
    assert list(books.GetStrings()) == ["A", "B, in Harbour Lights", "C", "D, in Harbour Lights"]
    assert list(books.GetCheckedItems()) == [0]
    books.SetCheckedItems([1, 2])
    click(dialog, "OK")
    # A was unticked, B and C were ticked, D belongs elsewhere and was left alone.
    assert [book.series for book in library.list_books()] == ["", DIARY, DIARY, LIGHTS]


# While a book is read.


@pytest.fixture
def being_read(make_book: MakeBook) -> Iterator[Any]:
    """A book of the series that a model is reading. It has the bank open and saves it."""
    book = make_book("Volume 2", series=DIARY)
    jobs.registry.start(book)
    yield book
    jobs.registry.finish()


def test_the_bank_of_a_series_that_is_read_stays_closed(
    keep: Keep, being_read: Any, questions: Questions
) -> None:
    """The run would put the bank back as it was when it started."""
    bank_windows.edit_characters(None, DIARY.upper())
    assert questions.asked[0].startswith("'Volume 2' is being processed right now and adds to")


def test_the_bank_of_another_series_opens(
    keep: Keep, being_read: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []

    def show(dialog: Any) -> int:
        opened.append(dialog.record["name"])
        return int(wx.ID_OK)

    monkeypatch.setattr(bank_windows.CharactersDialog, "ShowModal", show)
    bank_windows.edit_characters(None, LIGHTS)
    assert opened == [LIGHTS]


def test_a_book_that_is_read_does_not_change_series(
    keep: Keep, being_read: Any, make_book: MakeBook, questions: Questions, ended: list[int]
) -> None:
    make_book("Another")
    dialog = keep(bank_windows.BooksDialog(None, DIARY))
    books = find(dialog, f"Books in {DIARY}:")
    books.SetCheckedItems([0])
    click(dialog, "OK")
    assert "'Volume 2' is being processed right now" in questions.asked[0]
    assert ([book.series for book in library.list_books()], ended) == (["", DIARY], [])
    books.SetCheckedItems([0, 1])
    click(dialog, "OK")
    assert ([book.series for book in library.list_books()], ended) == ([DIARY, DIARY], [wx.ID_OK])
