import pytest

from core.importing import archive, folder, loose_images


@pytest.mark.parametrize(
    ("path", "title", "kind"),
    [
        ("C:/manga/Volume 3.cbz", "Volume 3", "book"),
        ("C:/manga/Ch1.CBZ", "Ch1", "book"),
        ("C:/manga/Vol. 1.zip", "Vol. 1", "book"),
        ("C:/manga/Ch1.PDF", "Ch1", "pdf"),
    ],
)
def test_an_archive_is_named_after_its_file(path: str, title: str, kind: str) -> None:
    assert archive(path) == (path, title, kind)


@pytest.mark.parametrize(
    ("path", "title"),
    [
        ("C:/manga/Chapter 12", "Chapter 12"),
        ("C:/manga/Chapter 12/", "Chapter 12"),
        ("D:/", "Folder"),
    ],
)
def test_a_folder_gives_its_own_name(path: str, title: str) -> None:
    assert folder(path) == (path, title, "folder")


def test_loose_images_are_the_same_book_in_any_order() -> None:
    one, other = (loose_images([f"C:/Pages/{n}.png" for n in order]) for order in ("12", "21"))
    assert one.title == "Pages"
    assert one.name == other.name == "C:/Pages/1.png|C:/Pages/2.png"


def test_a_book_is_found_again_by_every_version() -> None:
    """The folder of a book. With another, every book would be imported as new."""
    assert archive("C:/comics/1.cbz").book_folder == "a0f3b41dcdbc11fe"
    assert loose_images(["b.png", "a.png"]).book_folder == "8856e2a237113999"
