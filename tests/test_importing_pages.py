"""Getting the pages out of what the reader picked, into the folder of a book."""

import zipfile
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from core.importing.copying import NoPagesError, copy_pages
from core.importing.images import in_order, pages_of

# A PDF of two pages, by hand: pypdfium2 only reads them.
TWO_PAGES = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 600] /Contents 4 0 R >>\nendobj\n"
    b"4 0 obj\n<< /Length 44 >>\nstream\n"
    b"BT /F1 24 Tf 50 500 Td (Page One) Tj ET\nendstream\nendobj\n"
    b"5 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 600] /Contents 6 0 R >>\nendobj\n"
    b"6 0 obj\n<< /Length 44 >>\nstream\n"
    b"BT /F1 24 Tf 50 500 Td (Page Two) Tj ET\nendstream\nendobj\n"
    b"trailer\n<< /Size 7 /Root 1 0 R >>\n%%EOF"
)


def image(path: Path, size: tuple[int, int] = (60, 90), color: str = "white") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def copied(target: Path) -> list[str]:
    return sorted(file.name for file in target.iterdir())


def test_page_2_comes_before_page_10() -> None:
    names = ["Ch01/p010.png", "cover.png", "ch01/P002.png", "10.png", "2.png", "²/1.png"]
    assert sorted(names, key=in_order) == [
        "2.png",
        "10.png",
        "ch01/P002.png",
        "Ch01/p010.png",
        "cover.png",
        "²/1.png",
    ]


def widths(files: str | list[str]) -> list[int]:
    return [page.width for _total, page in pages_of(files, 1568)]


def test_a_folder_gives_the_images_right_in_it(tmp_path: Path) -> None:
    for width, name in ((3, "p10.PNG"), (2, "p9.jpg"), (9, "deeper/p1.png")):
        image(tmp_path / name, (width, 5))
    (tmp_path / "notes.txt").write_text("no image")
    assert widths(str(tmp_path)) == [2, 3]


def test_an_archive_gives_its_images_by_folder_and_number(tmp_path: Path) -> None:
    with zipfile.ZipFile(tmp_path / "book.CBZ", "w") as archive:
        names = ["ch1/p1.png", "ch1/p2.png", "ch1/p10.png", "ch2/p1.png"]
        for width, name in enumerate(names, start=1):
            archive.write(image(tmp_path / f"{width}.png", (width, 5)), name)
        archive.writestr("ch1/info.txt", "no image")
        archive.writestr("__MACOSX/ch1/._p1.png", b"of macOS")
    assert widths(str(tmp_path / "book.CBZ")) == [1, 2, 3, 4]


def test_a_pdf_is_drawn_as_large_as_is_wanted(tmp_path: Path) -> None:
    (tmp_path / "book.pdf").write_bytes(TWO_PAGES)
    sizes = [page.size for _total, page in pages_of(str(tmp_path / "book.pdf"), 1200)]
    assert sizes == [(800, 1200)] * 2


def test_something_else_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unsupported source type"):
        pages_of(str(tmp_path / "book.cbr"), 1568)


# Into the folder of the book.


def test_pages_are_numbered_and_no_larger_than_wanted(tmp_path: Path) -> None:
    large, small = image(tmp_path / "2.png", (5152, 1000)), image(tmp_path / "1.png", (8, 9))
    seen: list[tuple[int, int]] = []
    pages = tmp_path / "book" / "pages"
    count = copy_pages([str(large), str(small)], pages, lambda *done: seen.append(done))
    assert (count, seen) == (2, [(1, 2), (2, 2)])
    assert copied(pages) == ["0001.jpg", "0002.jpg"]
    sizes = [Image.open(pages / name).size for name in copied(pages)]
    assert sizes == [(8, 9), (2576, 500)]
    assert copied(tmp_path / "book") == ["pages"]


def test_a_strip_to_scroll_through_stays_wide_enough_to_read(tmp_path: Path) -> None:
    """At the size of a page, a strip of 800 by 12000 was a hundred pixels wide."""
    strips = [image(tmp_path / "1.png", (800, 12000)), image(tmp_path / "2.png", (2400, 9000))]
    copy_pages([str(strip) for strip in strips], tmp_path / "pages")
    sizes = [Image.open(tmp_path / "pages" / f"000{n}.jpg").size for n in (1, 2)]
    assert sizes == [(800, 12000), (1200, 4500)]


def test_more_pages_come_after_those_that_are_there(tmp_path: Path) -> None:
    pages = tmp_path / "pages"
    copy_pages([str(image(tmp_path / "1.png", color="white"))], pages)
    copy_pages([str(image(tmp_path / "2.png", color="black"))], pages, first=2)
    assert copied(pages) == ["0001.jpg", "0002.jpg"]
    colors: list[Any] = [Image.open(pages / name).getpixel((0, 0)) for name in copied(pages)]
    assert colors == [(255, 255, 255), (0, 0, 0)]


def test_what_fails_halfway_leaves_what_was_there(tmp_path: Path) -> None:
    pages = tmp_path / "pages"
    good = image(tmp_path / "1.png")
    copy_pages([str(good)], pages)
    (tmp_path / "2.png").write_bytes(b"not an image")
    with pytest.raises(OSError):
        copy_pages([str(good), str(tmp_path / "2.png")], pages, first=2)
    with pytest.raises(NoPagesError):
        copy_pages([], pages)
    assert copied(pages) == ["0001.jpg"]
    assert not (tmp_path / "pages.new").exists()


@pytest.mark.parametrize("mode", ["RGBA", "LA", "P"])
def test_a_transparent_page_is_put_on_white_paper(tmp_path: Path, mode: str) -> None:
    """It turned black, and the black letters on it with it."""
    page = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    page.paste((0, 0, 0, 255), (0, 0, 20, 40))
    page.convert(mode).save(tmp_path / "1.png")
    copy_pages([str(tmp_path / "1.png")], tmp_path / "pages")
    kept = Image.open(tmp_path / "pages" / "0001.jpg").convert("L")
    letter, paper = kept.getpixel((5, 20)), kept.getpixel((35, 20))
    assert isinstance(letter, int) and isinstance(paper, int)
    assert letter < 30 and paper > 225


def test_a_photographed_page_stands_upright(tmp_path: Path) -> None:
    """A camera saves what it saw and adds how to turn it."""
    page = Image.new("RGB", (60, 90), "white")
    page.paste("black", (0, 0, 60, 20))
    turned = Image.Exif()
    turned[0x0112] = 6  # turn it a quarter to the right to look at it
    page.transpose(Image.Transpose.ROTATE_90).save(tmp_path / "1.jpg", exif=turned, quality=95)
    copy_pages([str(tmp_path / "1.jpg")], tmp_path / "pages")
    kept: Any = Image.open(tmp_path / "pages" / "0001.jpg").convert("L")
    assert kept.size == (60, 90)
    assert kept.getpixel((30, 5)) < 30
    assert kept.getpixel((30, 80)) > 225


def test_a_scan_with_more_shades_keeps_them(tmp_path: Path) -> None:
    """65,536 shades of grey became a white page."""
    scan = Image.new("I;16", (256, 10))
    scan.putdata([column * 257 for _row in range(10) for column in range(256)])
    scan.save(tmp_path / "1.png")
    copy_pages([str(tmp_path / "1.png")], tmp_path / "pages")
    kept: Any = Image.open(tmp_path / "pages" / "0001.jpg").convert("L")
    for shade in (0, 128, 255):
        assert kept.getpixel((shade, 5)) == pytest.approx(shade, abs=5)


def test_fine_coloured_lines_survive(tmp_path: Path) -> None:
    """Saving with half the colours smeared thin red lines into the paper beside them."""
    page = Image.new("RGB", (200, 200), "white")
    for column in range(0, 200, 2):
        page.paste((220, 0, 0), (column, 0, column + 1, 200))
    page.save(tmp_path / "1.png")
    copy_pages([str(tmp_path / "1.png")], tmp_path / "pages")
    kept: Any = Image.open(tmp_path / "pages" / "0001.jpg")
    line, paper = kept.getpixel((100, 100)), kept.getpixel((101, 100))
    assert line[0] - line[1] > 180
    assert paper[0] - paper[1] < 40
