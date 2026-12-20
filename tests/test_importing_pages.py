"""Getting the pages out of what the reader picked, into the folder of a book."""

import io
import os
import struct
import subprocess
import zipfile
import zlib
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from core.importing.archives import UnpackError, in_order
from core.importing.copying import NoPagesError, copy_pages
from core.importing.images import pages_of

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
        pages_of(str(tmp_path / "book.doc"), 1568)


def rar(path: Path, files: dict[str, bytes]) -> Path:
    """By hand, with nothing made smaller: no program may make one. Version 4, as most CBRs."""

    def block(kind: int, flags: int, rest: bytes) -> bytes:
        head = struct.pack("<BHH", kind, flags, 7 + len(rest)) + rest
        return struct.pack("<H", zlib.crc32(head) & 0xFFFF) + head

    packed = b"Rar!\x1a\x07\x00" + block(0x73, 0, bytes(6))
    for name, data in files.items():
        named, size, stored = name.encode(), len(data), 0x30
        told = (size, size, 2, zlib.crc32(data), 0, 20, stored, len(named), 32)
        packed += block(0x74, 0x8000, struct.pack("<IIBIIBBHI", *told) + named) + data
    path.write_bytes(packed)
    return path


def picture(width: int) -> bytes:
    drawn = io.BytesIO()
    Image.new("RGB", (width, 5), "white").save(drawn, "PNG")
    return drawn.getvalue()


COMIC = {
    "ch1\\p10.png": picture(3),
    "ch1\\p9.png": picture(2),
    "info.txt": b"none",
    "a.png": picture(1),
}


@pytest.mark.parametrize("name", ["book.cbr", "漫画 é.RAR", "really a rar.cbz"])
def test_a_rar_gives_its_images_in_order(tmp_path: Path, name: str) -> None:
    """Also when somebody called it a ZIP."""
    assert widths(str(rar(tmp_path / name, COMIC))) == [1, 2, 3]


def test_pages_that_have_the_same_name_are_all_there(tmp_path: Path) -> None:
    twice = rar(tmp_path / "1.cbr", {"a.png": picture(1), "b.png": picture(2)}).read_bytes()
    more = rar(tmp_path / "2.cbr", {"a.png": picture(3), "c.png": picture(4)}).read_bytes()
    start = 7 + 13  # what is in front of the first file
    (tmp_path / "book.cbr").write_bytes(twice + more[start:])
    assert widths(str(tmp_path / "book.cbr")) == [1, 3, 2, 4]


@pytest.mark.parametrize("name", ["book.cbz", "book.cb7"])
def test_a_folder_that_is_called_an_image_is_none(tmp_path: Path, name: str) -> None:
    image(tmp_path / "pages" / "Comic 01.jpg" / "1.png", (6, 5))
    pack(tmp_path / name, tmp_path / "pages")
    assert widths(str(tmp_path / name)) == [6]


def pack(archive: Path, folder: Path) -> None:
    """With the program of Windows, which writes ZIP and 7z. Nothing is made smaller."""
    kind = "zip" if archive.suffix == ".cbz" else "7zip"
    tar = Path(os.environ["SYSTEMROOT"], "System32", "tar.exe")
    how = ["--format", kind, "--options", "compression=store"]
    names = [file.name for file in sorted(folder.iterdir())]
    subprocess.run([tar, *how, "-cf", archive, "-C", folder, *names], check=True)


def test_a_page_that_is_damaged_is_not_taken_for_the_one_before(tmp_path: Path) -> None:
    for number in (1, 2, 3):
        image(tmp_path / "pages" / f"{number}.png", (number, 5))
    pack(tmp_path / "book.cb7", tmp_path / "pages")
    packed = bytearray((tmp_path / "book.cb7").read_bytes())
    packed[packed.index(b"IHDR", packed.index(b"IHDR") + 1) + 5] ^= 1
    (tmp_path / "book.cb7").write_bytes(packed)
    with pytest.raises(UnpackError):
        widths(str(tmp_path / "book.cb7"))


def test_a_zip_that_is_called_a_rar_is_still_a_zip(tmp_path: Path) -> None:
    with zipfile.ZipFile(tmp_path / "book.cbr", "w") as archive:
        archive.writestr("1.png", picture(7))
    assert widths(str(tmp_path / "book.cbr")) == [7]


def test_a_rar_that_is_damaged_or_none_at_all_is_told(tmp_path: Path) -> None:
    """Pages must not go missing without a word."""
    whole = rar(tmp_path / "whole.cbr", COMIC).read_bytes()
    for damaged in (whole[:-40], b"This is no archive."):
        (tmp_path / "damaged.cbr").write_bytes(damaged)
        with pytest.raises(UnpackError, match="could not be unpacked"):
            widths(str(tmp_path / "damaged.cbr"))


NAMES = ("unused", "cover", "one é", "two", "bare", "Bob's Q&A", "No #1?")
CONTAINER = """<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>"""
PACKAGE = """<package xmlns="http://www.idpf.org/2007/opf">
<manifest>
<item id="z" href="z.xhtml"/>
<item id="a" href="text/a.xhtml"/>
<item id="c" href="c.xhtml"/>
<item id="i" href="art/bare.png"/>
</manifest>
<spine><itemref idref="c"/><itemref idref="z"/><itemref idref="a"/><itemref idref="i"/></spine>
</package>"""


def epub(path: Path, container: str = CONTAINER, last: str = "") -> Path:
    """A cover that is there twice, two pages and a bare image, in an order that only the list
    knows."""
    files = {
        "META-INF/container.xml": container,
        "OEBPS/book.opf": PACKAGE,
        "OEBPS/c.xhtml": '<img alt="" src="art/cover.png"/>',
        "OEBPS/z.xhtml": """<img class='x' src='art/cover.png' />
            <svg><image xlink:href="art/one%20é.png"/></svg>""",
        "OEBPS/text/a.xhtml": last or '<img src="../art/two.png"><img src="https://x.org/ad.png">',
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
        for width, name in enumerate(NAMES, start=1):
            archive.writestr(f"OEBPS/art/{name}.png", picture(width))
    return path


def test_an_epub_gives_its_images_in_the_order_of_the_book(tmp_path: Path) -> None:
    assert widths(str(epub(tmp_path / "book.epub"))) == [2, 3, 4, 5]


@pytest.mark.parametrize(
    "page",
    [
        '<img src="../art/Bob\'s Q&amp;A.png"/>',
        "<IMG alt='A -> B' SRC='../art/Bob&#39;s%20Q&amp;A.png'>",
        '<svg:svg><svg:image xlink:href="../art/Bob\'s%20Q%26A.png#whole"/></svg:svg>',
        '<!-- <img src="old.png"> --><image href="../art/Bob\'s Q&amp;A.png"></image>',
    ],
)
def test_a_link_in_an_epub_can_be_written_in_many_ways(tmp_path: Path, page: str) -> None:
    assert widths(str(epub(tmp_path / "book.epub", last=page))) == [2, 3, 6, 5]


@pytest.mark.parametrize(
    "page",
    [
        '<img src="../art/No #1?.png"/>',  # not as it should be written, and common
        '<image ns1:href="../art/No%20%231%3F.png"/>',
        '<img src="..\\art\\No #1?.png "/>',
        '<img src="../art/logo.png"/><img src="../art/No #1?.png"/><img src="../art/line.svg"/>',
    ],
)
def test_a_link_that_is_written_wrongly_is_followed(tmp_path: Path, page: str) -> None:
    """What is not there beside a picture that is, is an ornament."""
    assert widths(str(epub(tmp_path / "book.epub", last=page))) == [2, 3, 7, 5]


@pytest.mark.parametrize("file", ["three.png", "three.svg"])
def test_a_page_without_its_picture_is_told(tmp_path: Path, file: str) -> None:
    missing = epub(tmp_path / "book.epub", last=f'<img src="../art/{file}"><img src="gone.png">')
    with pytest.raises(ValueError, match=f"^1 page of this file .* such as OEBPS/art/{file}"):
        widths(str(missing))


def test_a_page_with_words_only_is_no_page_of_a_comic(tmp_path: Path) -> None:
    words = '<p>Once.</p><svg><image href="#drawn"/></svg><img src="data:image/png;base64,AAAA">'
    assert widths(str(epub(tmp_path / "book.epub", last=words))) == [2, 3, 5]


@pytest.mark.parametrize("broken", ["<container/>", "no xml"])
def test_an_epub_that_cannot_be_read_is_told(tmp_path: Path, broken: str) -> None:
    damaged = epub(tmp_path / "book.epub", container=broken)
    with pytest.raises(UnpackError):
        widths(str(damaged))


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
