"""What the reader picked to make one book of, and how that is called."""

import hashlib
from pathlib import Path
from typing import NamedTuple

from core.texts import tr


class Source(NamedTuple):
    files: str | list[str]
    title: str
    kind: str  # as Book.source_kind

    @property
    def name(self) -> str:
        """The same for the same files, so a book is recognised when it comes again."""
        return self.files if isinstance(self.files, str) else "|".join(sorted(self.files))

    @property
    def book_folder(self) -> str:
        """Made from the name, also by every version that was released."""
        return hashlib.sha1(self.name.encode()).hexdigest()[:16]


def archive(path: str) -> Source:
    kind = "pdf" if path.lower().endswith(".pdf") else "book"
    return Source(path, Path(path).stem or tr("common-book"), kind)


def folder(path: str) -> Source:
    return Source(path, Path(path).name or tr("library-folder"), "folder")


def loose_images(paths: list[str]) -> Source:
    return Source(paths, Path(paths[0]).parent.name or tr("library-image-batch"), "images")
