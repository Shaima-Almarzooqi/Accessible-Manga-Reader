"""One book: what is kept of it, and what still has to be read."""

import json
from pathlib import Path
from typing import Any

import pytest

from core import ask
from core.exporting import web
from core.library import Book
from core.speech import lines_to_read

from .conftest import MakeBook


def saved(book: Book) -> Any:
    return json.loads(book.path.read_text(encoding="utf-8"))


def test_everything_comes_back(tmp_path: Path) -> None:
    book = Book(
        tmp_path,
        title="Harbour Lights",
        source="C:/comics/1.cbz",
        source_kind="images",
        page_count=3,
        left_out=[3],
        scripts={1: 'Aiko: "ありがとう ♪"', 3: "Panel 1: x"},
        old_scripts={2: "As it was."},
        character_notes="Ann: red hair",
        script_style="story",
        output_language="Frisian",
        user_instructions="Call the dog Rex.",
        series="Harbour",
        use_character_bank=False,
        last_position=42,
        last_page=2,
        last_panel=1,
        position=7,
    )
    book.save()
    again = Book.load(tmp_path)
    assert vars(again) | {"_saving": None} == vars(book) | {"_saving": None}
    assert list(tmp_path.iterdir()) == [book.path]


def test_a_book_of_an_older_version_still_opens(tmp_path: Path) -> None:
    """Before there were styles, every book was read by panel."""
    old = {"title": "Old", "page_count": 2, "scripts": {"1": "Panel 1: A door."}, "unknown": 1}
    (tmp_path / "book.json").write_text(json.dumps(old), encoding="utf-8")
    book = Book.load(tmp_path)
    assert (book.style, book.source_kind, book.last_page) == ("panel", "book", 1)
    assert (book.use_character_bank, book.scripts) == (True, {1: "Panel 1: A door."})


@pytest.mark.parametrize("content", ["{", "[]", '{"page_count": "many"}'])
def test_what_is_no_book_is_not_taken_for_an_empty_one(tmp_path: Path, content: str) -> None:
    """Saved again, it would be: with all that was in it gone."""
    (tmp_path / "book.json").write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        Book.load(tmp_path)


@pytest.mark.parametrize(
    ("chosen", "scripts", "style"),
    [
        ("story", {}, "story"),
        ("", {}, ""),
        ("", {1: "x"}, "panel"),
        ("nonsense", {1: "x"}, "panel"),
    ],
)
def test_the_style_of_a_book(chosen: str, scripts: dict[int, str], style: str) -> None:
    book = Book(Path("nowhere"), script_style=chosen, scripts=scripts)
    assert book.style == style
    assert (book.shows_labels(True), book.shows_labels(False)) == (style != "story", False)


def test_what_is_left_to_read(tmp_path: Path) -> None:
    book = Book(tmp_path, page_count=4, scripts={1: "a", 3: "c", 99: "of no page"})
    assert (book.unprocessed_pages(), book.processed_count()) == ([2, 4], 2)
    assert not book.is_complete()
    book.scripts |= {2: "b", 4: "d"}
    assert book.is_complete()
    assert not Book(tmp_path).is_complete()


def test_pages_are_forgotten_one_by_one_or_all(tmp_path: Path) -> None:
    book = Book(tmp_path, page_count=3, scripts={1: "a", 2: "b"}, character_notes="Ann")
    assert book.clear_pages([2, 3, 99]) == [2]
    assert (book.scripts, book.character_notes) == ({1: "a"}, "Ann")
    assert book.clear_pages([2]) == []
    book.script_style = "story"
    book.start_over()
    assert (book.scripts, book.character_notes, book.style) == ({}, "", "story")


def test_old_text_goes_wherever_the_book_goes(make_book: MakeBook) -> None:
    """Into an export, a web page, a recording, and along with a question about the page."""
    book: Book = make_book("A", pages=1, read=1)
    book.start_over()
    assert "A door." in web.build(book, labels=True, language="English")
    assert "A door." in "\n".join(lines_to_read(book, labels=True))
    asked = ask.build_ask_content(book, [1], "What?")
    assert "A door." in "\n".join(block.get("text", "") for block in asked)


def test_a_book_is_read_without_its_images(make_book: MakeBook) -> None:
    book: Book = make_book("A", pages=2, read=2)
    assert (book.has_page_images(), book.has_all_page_images()) == (True, True)
    assert book.page_images_size() == sum(file.stat().st_size for file in book.images.iterdir())
    Path(book.page_image_path(2)).unlink()
    assert (book.has_page_images(), book.has_all_page_images()) == (True, False)
    book.delete_page_images()
    assert (book.has_page_images(), book.page_images_size()) == (False, 0)
    assert Book.load(book.workspace).is_complete()


def test_the_mark_of_the_reader_is_a_file_of_its_own(make_book: MakeBook) -> None:
    """Versions that were released look for it there."""
    book: Book = make_book("A", read=2, last_page=2)
    assert not book.finished
    assert book.set_finished(True)
    assert (book.workspace / "finished").exists()
    assert "finished" not in saved(book)
    assert Book.load(book.workspace).finished
    assert not book.set_finished(False)
    assert not book.set_finished(False)
    assert Book.load(book.workspace).last_page == 2


def test_a_mark_that_cannot_be_kept_is_not_there(tmp_path: Path) -> None:
    assert not Book(tmp_path / "gone").set_finished(True)


def test_old_text_is_there_until_the_new_one_is(tmp_path: Path) -> None:
    book = Book(tmp_path, page_count=3, scripts={1: "a", 2: "b"})
    book.clear_pages([2])
    book.save()
    again = Book.load(tmp_path)
    assert [again.text_of(page) for page in again.pages] == ["a", "b", ""]
    assert (again.unprocessed_pages(), again.can_be_read()) == ([2, 3], True)
    again.store(2, "new")
    assert (again.text_of(2), again.old_scripts) == ("new", {})
    again.start_over()
    assert (again.processed_count(), again.text_of(2)) == (0, "new")
    assert not Book(tmp_path, page_count=1).can_be_read()


def test_a_deleted_book_is_not_made_again_by_who_still_has_it_open(tmp_path: Path) -> None:
    book = Book(tmp_path / "gone", title="A")
    book.deleted = True
    book.save()
    assert not book.workspace.exists()


def test_pages_that_are_left_out_are_not_read_not_shown_and_can_come_back(
    make_book: MakeBook,
) -> None:
    book = make_book("A", pages=5, read=2)
    book.choose_pages([2, 3, 4])
    assert book.unprocessed_pages() == [3, 4]
    assert (book.processed_count(), book.is_complete()) == (1, False)
    book.store(3, "Panel 1: Rain.")
    book.store(4, "Panel 1: Sun.")
    assert book.is_complete()
    for text in ("\n".join(lines_to_read(book, labels=False)), web.build(book, False, "English")):
        assert "Rain." in text
        assert "Page 1." not in text
        assert "not been processed" not in text
    assert "Page 1." not in "".join(lines_to_read(book, labels=False, pages=[1, 2]))
    book.choose_pages(book.pages)
    assert (book.left_out, book.unprocessed_pages()) == ([], [5])
    assert "Page 1." in "".join(lines_to_read(book, labels=False))


def test_a_book_of_which_only_left_out_pages_were_read_has_nothing_to_read(
    make_book: MakeBook,
) -> None:
    book = make_book("A", pages=3, read=1, left_out=[1])
    assert not book.can_be_read()
