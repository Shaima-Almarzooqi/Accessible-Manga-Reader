"""Which series a book belongs to, going by its title and where it came from."""

import hashlib
import re
import unicodedata
from collections.abc import Sequence
from pathlib import PureWindowsPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.library import Book

# What tells one book of a series from the next, at the end of a title:
# "Riverside Diary v14 (2012)" and "Riverside Diary #15" are one series.
_BOOK_MARKER = re.compile(
    r"""(?ix)
    \s*(?:
        [\[(][^\])]*[\])]        # (2012), [Digital], (Batch 2)
      | (?<![A-Za-z0-9])(?:v|c|vol|volume|ch|chap|chapter|part|pt|book
          |episode|ep)\s*\.?\s*\d+
      | \#\s*\d+
      | \bbatch\s*\d+
    )\s*$
    """
)
_PUNCTUATION_AT_THE_END = re.compile(r"[\s\-–—_,:;.]+$")
_NOT_IN_A_FOLDER_NAME = re.compile(r"[^A-Za-z0-9]+")

# Files that were saved a chapter at a time: "Ch001", "Vol01", "[Scan] v3", "01".
_ONLY_MARKERS = re.compile(
    r"""(?ix)
    (?:
        v|c|vol|volume|ch|chap|chapter|part|pt|book|episode|ep|raw|scan|digital|batch
      | \#
      | \d
      | [\s\-–—_,:;.\[\](){}]
    )*
    """
)

# Folders that hold comics rather than name one. A chapter kept at
# "Downloads/Manga/Ch001" has no series name to find, and offering "Manga"
# would file unrelated series together.
_CONTAINER_FOLDERS = frozenset(
    [
        "manga",
        "manhwa",
        "manhua",
        "webtoon",
        "webtoons",
        "comic",
        "comics",
        "books",
        "book",
        "downloads",
        "download",
        "documents",
        "desktop",
        "library",
        "reading",
        "scans",
        "scan",
        "raw",
        "raws",
        "new",
        "unsorted",
        "temp",
        "tmp",
    ]
)
_LEVELS_TO_CLIMB = 3


def series_name_from_title(title: str) -> str:
    """The title without what belongs to this one book, or all of it if nothing is left."""
    name, before = title.strip(), ""
    while name != before:  # "v14 (2012)" is two markers
        before = name
        name = _PUNCTUATION_AT_THE_END.sub("", _BOOK_MARKER.sub("", name))
    return name.strip() or title.strip()


def says_nothing_about_the_series(title: str) -> bool:
    """Whether a title only numbers the book.

    As a suggestion it would give two unrelated series one bank, and the people of
    the one would be used to read the other.
    """
    return bool(_ONLY_MARKERS.fullmatch(title.strip()))


def series_name_from_source(source: str) -> str:
    """The first nearby folder that names the series, or ""."""
    first = source.split("|")[0].strip()  # of the several pictures of one book
    if not first:
        return ""
    folder = PureWindowsPath(first).parent
    immediate = series_name_from_title(folder.name)
    if immediate and not says_nothing_about_the_series(immediate):
        # Keep the established meaning of an ordinary parent folder. Climbing is
        # for an image folder whose own name is only a chapter marker.
        return immediate
    for _level in range(_LEVELS_TO_CLIMB):
        if not folder.name:
            break
        # A folder directly inside Users or home is an account, not a series.
        if folder.parent.name.lower() in {"users", "home"}:
            break
        name = series_name_from_title(folder.name)
        if (
            name
            and not says_nothing_about_the_series(name)
            and name.strip().lower() not in _CONTAINER_FOLDERS
        ):
            return name
        parent = folder.parent
        if parent == folder:
            break
        folder = parent
    return ""


def suggested_series_name(book: "Book") -> str:
    """What to offer as the series of a book. "" rather than a name that only looks right."""
    if chosen := book.series.strip():
        return str(chosen)
    if not says_nothing_about_the_series(book.title):
        return series_name_from_title(book.title)
    return series_name_from_source(book.source)


def slug(name: str) -> str:
    """A folder name, the same for every spelling of a name in Latin letters.

    Of a Japanese or Arabic name nothing is left, so a number made from the name
    keeps two of those apart.
    """
    name = name.strip()
    letters = unicodedata.normalize("NFKD", name.lower())
    plain = "".join(letter for letter in letters if not unicodedata.combining(letter))
    short = _NOT_IN_A_FOLDER_NAME.sub("-", plain).strip("-")
    if len(short) >= 3:
        return short
    if not name:
        return "series"
    return f"{short or 'series'}-{hashlib.sha256(name.encode()).hexdigest()[:10]}"


def same_series(one: str, other: str) -> bool:
    return bool(one and other) and slug(one) == slug(other)


def index_of_series(names: Sequence[str], wanted: str) -> int | None:
    """Where a series is in a list, however it is spelled."""
    return next((index for index, name in enumerate(names) if same_series(name, wanted)), None)
