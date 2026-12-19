"""The pages in one file: a ZIP, an EPUB, or anything else that Windows can unpack."""

import ctypes
import os
import posixpath
import re
import tempfile
import zipfile
from collections.abc import Container, Iterable, Iterator
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote
from xml.etree import ElementTree

from PIL import Image

from core.texts import tr

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}

# How many there are in all, and the next one.
Page = tuple[int, Image.Image]


class UnpackError(ValueError):
    def __init__(self, reason: object) -> None:
        super().__init__(tr("import-cannot-unpack", reason=reason))


def in_order(name: str) -> list[str | int]:
    """Sorts page 2 before page 10."""
    parts = re.split(r"(\d+)", name.lower())
    return [int(part) if part.isdecimal() else part for part in parts]


def _is_image(name: str) -> bool:
    """A folder is none, whatever it is called, and with a dot in front it is of macOS."""
    path = PurePosixPath(name)
    wanted = path.suffix.lower() in SUFFIXES and not path.name.startswith(".")
    return wanted and not name.endswith("/")


def _pages_among(names: Iterable[str]) -> list[str]:
    return sorted(filter(_is_image, names), key=in_order)


def from_zip(path: Path) -> Iterator[Page]:
    with zipfile.ZipFile(path) as archive:
        yield from _images_in(archive, _pages_among(archive.namelist()))


def _images_in(archive: zipfile.ZipFile, names: list[str]) -> Iterator[Page]:
    for name in names:
        with archive.open(name) as file, Image.open(file) as image:
            yield len(names), image


# EPUB: a ZIP with web pages, and a list that says in which order they are read.


def from_epub(path: Path) -> Iterator[Page]:
    try:
        with zipfile.ZipFile(path) as archive:
            yield from _images_in(archive, _in_reading_order(archive))
    except (zipfile.BadZipFile, ElementTree.ParseError, LookupError) as error:
        raise UnpackError(error) from error


def _in_reading_order(archive: zipfile.ZipFile) -> list[str]:
    """The images on the pages of the book, each once: a cover can be there twice. A page can
    also be nothing but an image. Raises ValueError for a page of which no image is there."""
    container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
    package = container.findall(".//{*}rootfile")[0].get("full-path", "")
    book = ElementTree.fromstring(archive.read(package))
    files = {item.get("id"): item.get("href", "") for item in book.findall(".//{*}item")}
    there = set(archive.namelist())
    images: dict[str, None] = {}
    missing: list[str] = []
    for entry in book.findall(".//{*}itemref"):
        page = _beside(package, files[entry.get("idref")], there)
        links = [page] if _is_image(page) else _links_on(page, archive, there)
        found = [link for link in links if link in there and _is_image(link)]
        images |= dict.fromkeys(found)
        if links and not found:
            missing.append(links[0])
    if missing:
        raise ValueError(tr("import-pages-missing", count=len(missing), name=missing[0]))
    return list(images)


def _links_on(page: str, archive: zipfile.ZipFile, there: Container[str]) -> list[str]:
    """What the images on a page refer to in the archive."""
    found = _Images()
    found.feed(archive.read(page).decode("utf-8", errors="replace"))
    return [_beside(page, link, there) for link in found.links]


class _Images(HTMLParser):
    """The links to images on a page, without those to the internet."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if _bare(tag) in ("img", "image"):
            links = [(value or "").strip() for name, value in attrs if _bare(name) in _LINKS]
            self.links += [link for link in links if link and not _ELSEWHERE.match(link)]


_LINKS = ("src", "href")
# On the internet, in the link itself, or on the same page.
_ELSEWHERE = re.compile(r"[a-z]{2,}:|//|#", re.IGNORECASE)


def _bare(name: str) -> str:
    """Without what stands before a colon, as in svg:image and xlink:href."""
    return name.rpartition(":")[2]


def _beside(file: str, link: str, there: Container[str]) -> str:
    """The name in the archive that a link in a file means. One with # or ? should be written in
    another way, but often is not: "No #1.png"."""

    def name(link: str) -> str:
        path = unquote(link.replace("\\", "/"))
        return posixpath.normpath(posixpath.join(posixpath.dirname(file), path))

    whole = name(link)
    return whole if whole in there else name(re.split("[#?]", link, maxsplit=1)[0])


# RAR, 7z and whatever else. Windows 10 and 11 have libarchive, the library behind tar.exe. That
# program itself will not do: it passes over a page whose name is in another script.

_AT_ONCE = 1 << 20
_OK, _END, _WARNING = 0, 1, -20
_FOLDER = 0o040000


def from_windows(path: Path) -> Iterator[Page]:
    """Everything is unpacked first: these can only be read from front to back, and the pages
    can stand in any order."""
    with tempfile.TemporaryDirectory() as folder:
        files = sorted(_unpack(path, Path(folder)), key=lambda file: in_order(file[0]))
        for _name, file in files:
            with Image.open(file) as image:
                yield len(files), image


def _library() -> ctypes.CDLL:
    try:
        library = ctypes.CDLL(str(Path(os.environ["SYSTEMROOT"], "System32", "archiveint.dll")))
    except OSError as error:
        raise UnpackError(error) from error
    library.archive_read_new.restype = ctypes.c_void_p
    library.archive_entry_pathname_w.restype = ctypes.c_wchar_p
    library.archive_entry_pathname_w.argtypes = [ctypes.c_void_p]
    library.archive_error_string.restype = ctypes.c_char_p
    library.archive_read_data.restype = ctypes.c_ssize_t
    library.archive_read_data.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
    return library


def _unpack(path: Path, folder: Path) -> list[tuple[str, Path]]:
    """The name of each image, and where it is now: under a number, because a name in an archive
    can point anywhere and can be there twice."""
    library = _library()
    archive = ctypes.c_void_p(library.archive_read_new())

    def checked(result: int, lowest: int = _WARNING) -> int:
        if result < lowest:
            reason = library.archive_error_string(archive) or b""
            raise UnpackError(reason.decode(errors="replace"))
        return result

    files: list[tuple[str, Path]] = []
    try:
        library.archive_read_support_filter_all(archive)
        library.archive_read_support_format_all(archive)
        checked(library.archive_read_open_filename_w(archive, str(path), ctypes.c_size_t(_AT_ONCE)))
        entry = ctypes.c_void_p()
        part = ctypes.create_string_buffer(_AT_ONCE)
        while checked(library.archive_read_next_header(archive, ctypes.byref(entry))) != _END:
            name = (library.archive_entry_pathname_w(entry) or "").replace("\\", "/")
            if library.archive_entry_filetype(entry) == _FOLDER or not _is_image(name):
                continue
            files.append((name, folder / str(len(files))))
            with files[-1][1].open("wb") as file:
                # A warning here is a page that is damaged.
                while size := checked(library.archive_read_data(archive, part, _AT_ONCE), _OK):
                    file.write(part.raw[:size])
    finally:
        library.archive_read_free(archive)
    return files
