"""The list of books: in what order, and what is on it."""

import shutil

import pytest

from core import config, library

from .conftest import MakeBook


def titles() -> list[str]:
    return [book.title for book in library.list_books()]


def move(title: str, direction: int) -> bool:
    (book,) = [book for book in library.list_books() if book.title == title]
    return library.move_book(book, direction)


@pytest.fixture(autouse=True)
def fruit(make_book: MakeBook) -> None:
    for title in ("Cherry", "apple", "Banana"):
        make_book(title)


def test_until_one_is_moved_it_goes_by_title() -> None:
    assert titles() == ["apple", "Banana", "Cherry"]
    library.create_book("z", "Aubergine", "source")
    assert titles() == ["apple", "Aubergine", "Banana", "Cherry"]


def test_a_book_goes_up_or_down_and_stops_at_the_end() -> None:
    assert move("Cherry", -1)
    assert titles() == ["apple", "Cherry", "Banana"]
    assert move("apple", 1)
    assert titles() == ["Cherry", "apple", "Banana"]
    assert not move("Cherry", -1)
    assert not move("Banana", 1)
    assert titles() == ["Cherry", "apple", "Banana"]


def test_new_books_come_last_once_there_is_an_order() -> None:
    move("Cherry", -1)
    library.create_book("z", "Zebra", "source")
    library.create_book("m", "Mango", "source")
    assert titles() == ["apple", "Cherry", "Banana", "Zebra", "Mango"]
    move("Mango", -1)
    assert titles()[-2:] == ["Mango", "Zebra"]


def test_the_same_book_again_is_the_one_that_was_there() -> None:
    (book,) = [book for book in library.list_books() if book.title == "Cherry"]
    book.set_finished(True)
    again = library.create_book(book.workspace.name, "Another name", "source")
    assert (again.title, again.finished) == ("Cherry", True)


def test_a_new_book_does_not_get_the_mark_of_a_deleted_one() -> None:
    """Deleting can leave a file behind that another program holds."""
    (book,) = [book for book in library.list_books() if book.title == "Cherry"]
    book.set_finished(True)
    book.path.unlink()
    assert not library.create_book(book.workspace.name, "Something else", "source").finished


def test_a_book_that_cannot_be_read_is_left_out_and_left_alone() -> None:
    broken = config.books_dir() / "cherry" / "book.json"
    broken.write_text('{"title": "Cher', encoding="utf-8")
    move("apple", 1)
    assert titles() == ["Banana", "apple"]
    assert broken.read_text(encoding="utf-8") == '{"title": "Cher'


def test_a_deleted_book_is_gone() -> None:
    library.delete_book(library.list_books()[0])
    assert titles() == ["Banana", "Cherry"]


def test_whoever_asks_for_a_book_gets_the_same_one() -> None:
    """A run and a window each had a copy, and the last to save put the rest back."""
    running = library.list_books()[0]
    listed = library.list_books()[0]
    listed.title = "Another name"
    listed.save()
    running.store(1, "Panel 1: A door.")
    running.save()
    saved = library.Book.load(running.workspace)
    assert (saved.title, saved.scripts) == ("Another name", {1: "Panel 1: A door."})
    assert library.create_book(running.workspace.name, "x", "source") is running


def test_a_book_that_comes_back_is_another_one() -> None:
    old = library.list_books()[0]
    library.delete_book(old)
    new = library.create_book(old.workspace.name, "New", "source")
    old.save()
    assert new is not old
    assert library.Book.load(new.workspace).title == "New"


def test_a_book_that_could_not_be_deleted_is_still_a_book(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another program can hold its file. The next change to it has to be kept again."""
    book = library.list_books()[0]
    monkeypatch.setattr(shutil, "rmtree", lambda *_, **__: None)
    library.delete_book(book)
    again = library.list_books()[0]
    again.title = "Still here"
    again.save()
    assert library.Book.load(book.workspace).title == "Still here"
