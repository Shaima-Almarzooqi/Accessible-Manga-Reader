"""The pages in one file: a ZIP, an EPUB, or anything else that Windows can unpack."""

import ctypes
import os
import posixpath
import re
import tempfile
import zipfile
from collections.abc import Iterable, Iterator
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
    """With a dot in front it is of macOS, and none."""
    path = PurePosixPath(name)
    return path.suffix.lower() in SUFFIXES and not path.name.startswith(".")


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
    also be nothing but an image."""
    container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
    package = container.findall(".//{*}rootfile")[0].get("full-path", "")
    book = ElementTree.fromstring(archive.read(package))
    files = {item.get("id"): item.get("href", "") for item in book.findall(".//{*}item")}
    images: dict[str, None] = {}
    for entry in book.findall(".//{*}itemref"):
        page = _beside(package, files[entry.get("idref")])
        if _is_image(page):
            images[page] = None
            continue
        text = archive.read(page).decode("utf-8", errors="replace")
        for link in re.findall(r"<(?:img|image)\b[^>]*?(?:src|href)\s*=\s*[\"']([^\"']+)", text):
            images[_beside(page, link)] = None
    there = set(archive.namelist())
    return [name for name in images if name in there and _is_image(name)]


def _beside(file: str, link: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(file), unquote(link)))


# RAR, 7z and whatever else. Windows 10 and 11 have libarchive, the library behind tar.exe. That
# program itself will not do: it passes over a page whose name is in another script.

_AT_ONCE = 1 << 20
_OK, _END, _WARNING = 0, 1, -20


def from_windows(path: Path) -> Iterator[Page]:
    """Everything is unpacked first: these can only be read from front to back, and the pages
    can stand in any order."""
    with tempfile.TemporaryDirectory() as folder:
        files = _unpack(path, Path(folder))
        names = _pages_among(files)
        for name in names:
            with Image.open(files[name]) as image:
                yield len(names), image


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


def _unpack(path: Path, folder: Path) -> dict[str, Path]:
    """The images, under numbers, and which is which: a name in an archive can point anywhere."""
    library = _library()
    archive = ctypes.c_void_p(library.archive_read_new())

    def checked(result: int) -> int:
        if result < _WARNING:
            reason = library.archive_error_string(archive) or b""
            raise UnpackError(reason.decode(errors="replace"))
        return result

    files: dict[str, Path] = {}
    try:
        library.archive_read_support_filter_all(archive)
        library.archive_read_support_format_all(archive)
        checked(library.archive_read_open_filename_w(archive, str(path), ctypes.c_size_t(_AT_ONCE)))
        entry = ctypes.c_void_p()
        part = ctypes.create_string_buffer(_AT_ONCE)
        while checked(library.archive_read_next_header(archive, ctypes.byref(entry))) != _END:
            name = (library.archive_entry_pathname_w(entry) or "").replace("\\", "/")
            if not _is_image(name):
                continue
            files[name] = folder / str(len(files))
            with files[name].open("wb") as file:
                while size := checked(library.archive_read_data(archive, part, _AT_ONCE)):
                    file.write(part.raw[:size])
    finally:
        library.archive_read_free(archive)
    return files
