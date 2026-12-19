"""From what the reader picked to a book, and back when it goes wrong."""

from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import Image

from core import config, library
from core.importing import add_images, folder, import_book
from core.library import Book

from .conftest import books_on_disk


@pytest.fixture
def comic(app_data: Path, tmp_path: Path) -> Callable[[int], str]:
    def make(pages: int) -> str:
        path = tmp_path / "Harbour Lights"
        path.mkdir(exist_ok=True)
        for number in range(1, pages + 1):
            Image.new("RGB", (6, 9), "white").save(path / f"{number}.png")
        return str(path)

    return make


def test_a_book_is_made_once(comic: Callable[[int], str]) -> None:
    book, was_there = import_book(folder(comic(3)))
    assert (book.title, book.page_count, book.source_kind) == ("Harbour Lights", 3, "folder")
    assert not was_there
    assert import_book(folder(comic(3))) == (book, True)
    assert [(b.title, b.page_count) for b in books_on_disk()] == [("Harbour Lights", 3)]


def test_a_book_without_images_gets_them_again_and_keeps_its_text(
    comic: Callable[[int], str],
) -> None:
    book, _ = import_book(folder(comic(2)))
    book.scripts = {1: "Panel 1: A door.", 2: "Panel 1: Rain."}
    book.delete_page_images()
    again, was_there = import_book(folder(comic(2)))
    assert (again is book, was_there, book.has_all_page_images()) == (True, False, True)
    assert book.is_complete()


def test_text_of_images_that_were_added_stays_when_the_others_come_back(
    comic: Callable[[int], str],
) -> None:
    path = comic(2)
    book, _ = import_book(folder(path))
    add_images(book, [str(Path(path) / "1.png")])
    book.scripts = {page: f"Panel 1: Page {page}." for page in (1, 2, 3)}
    book.delete_page_images()
    import_book(folder(path))
    (kept,) = books_on_disk()
    assert (kept.page_count, kept.text_of(3)) == (3, "Panel 1: Page 3.")


def test_when_that_fails_the_text_is_still_there(comic: Callable[[int], str]) -> None:
    """The book was counted again first: without images it had no pages, and no text."""
    path = comic(2)
    book, _ = import_book(folder(path))
    book.scripts = {1: "Panel 1: A door.", 2: "Panel 1: Rain."}
    book.save()
    book.delete_page_images()
    (Path(path) / "2.png").write_bytes(b"not an image")
    with pytest.raises(OSError):
        import_book(folder(path))
    (kept,) = books_on_disk()
    assert (kept.is_complete(), kept.page_count, book.page_count) == (True, 2, 2)


def test_a_new_book_that_fails_leaves_no_folder(comic: Callable[[int], str]) -> None:
    path = comic(1)
    (Path(path) / "2.png").write_bytes(b"not an image")
    with pytest.raises(OSError):
        import_book(folder(path))
    assert list(config.books_dir().iterdir()) == []


def test_a_book_can_grow_also_without_its_first_images(
    comic: Callable[[int], str], tmp_path: Path
) -> None:
    book, _ = import_book(folder(comic(2)))
    book.scripts = {1: "a", 2: "b"}
    source, files = book.source, [str(tmp_path / "Harbour Lights" / f"{n}.png") for n in (1, 2)]
    assert add_images(book, files) == 2
    book.delete_page_images()
    assert add_images(book, files[:1]) == 1
    saved = Book.load(book.workspace)
    assert (saved.page_count, saved.unprocessed_pages(), saved.source) == (5, [3, 4, 5], source)
    assert Path(saved.page_image_path(5)).exists()
    assert library.book_in(book.workspace) is book
