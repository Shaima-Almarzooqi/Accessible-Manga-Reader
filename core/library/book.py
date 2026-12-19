"""One book: a folder with its page images, and book.json with all the rest.

That is written again after every batch of pages. So whatever stops a run, the next goes on
where it was, and nothing is paid for twice.
"""

import contextlib
import json
import shutil
import threading
from collections.abc import Iterable
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Self

from core import diagnostics
from core.book_view import Place, WholeBook

STYLES = ("panel", "story")


@dataclass(eq=False)
class Book:
    workspace: Path
    title: str = ""
    # What it was made of, and which kind that is. The folder is named after the source.
    source: str = ""
    source_kind: str = "book"  # book, pdf, images, folder
    page_count: int = 0
    scripts: dict[int, str] = field(default_factory=dict)  # the text of each page that was read
    character_notes: str = ""
    script_style: str = ""  # panel or story; empty until that is settled
    # What it was read in. An export is labelled with this: the setting may be another now.
    output_language: str = ""
    user_instructions: str = ""  # for the model, about this book
    series: str = ""  # empty until the reader says so
    use_character_bank: bool = True
    # Where the reader stopped: in the whole text, and by page and panel.
    last_position: int = 0
    last_page: int = 1
    last_panel: int = 0
    position: int = 0  # in the library; 0 for a book that was never moved

    def __post_init__(self) -> None:
        self.workspace = Path(self.workspace)
        self._saving = threading.Lock()

    # On disk.

    @property
    def path(self) -> Path:
        return self.workspace / "book.json"

    def save(self) -> None:
        """Write beside the file and swap, so a crash never leaves half a file."""
        with self._saving:  # a run and a window can do so at once
            data = {each.name: getattr(self, each.name) for each in fields(self)[1:]}
            data["scripts"] = {str(page): text for page, text in self.scripts.copy().items()}
            temporary = self.path.with_name(self.path.name + ".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.path)
        diagnostics.write(
            "library",
            "book saved",
            title=self.title,
            pages=self.page_count,
            scripts=len(self.scripts),
            series=self.series,
            notes=len(self.character_notes),
            language=self.output_language,
            finished=self.finished,
        )

    @classmethod
    def load(cls, workspace: Path) -> Self:
        """Read it from disk. Raises OSError or ValueError for what is no book."""
        book = cls(workspace)
        data: Any = json.loads(book.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{book.path} holds no book")
        for each in fields(book)[1:]:
            if each.name in data:
                kind = type(getattr(book, each.name))
                setattr(book, each.name, kind(data[each.name]))
        book.scripts = {int(page): text for page, text in book.scripts.items()}
        book.script_style = book.style
        return book

    # What was read.

    @property
    def style(self) -> str:
        """The style it has. A book from before there were styles is read by panel."""
        if self.script_style in STYLES:
            return self.script_style
        return "panel" if self.scripts else ""

    def shows_labels(self, wanted: bool) -> bool:
        """Whether "Panel 1 (top):" goes before a panel. A story has no panels."""
        return wanted and self.style != "story"

    @property
    def pages(self) -> range:
        return range(1, self.page_count + 1)

    def unprocessed_pages(self) -> list[int]:
        return [page for page in self.pages if page not in self.scripts]

    def processed_count(self) -> int:
        return self.page_count - len(self.unprocessed_pages())

    def is_complete(self) -> bool:
        return self.page_count > 0 and not self.unprocessed_pages()

    def full_text(self) -> str:
        """The whole book as one text, as the reader shows it."""
        return WholeBook(self, labels=True).text(Place(1))

    def start_over(self) -> None:
        """Forget every script, and the notes made of them. The style stays: it was chosen."""
        self.scripts = {}
        self.character_notes = ""

    def clear_pages(self, pages: Iterable[int]) -> list[int]:
        """Forget the scripts of these pages. Returns which of them had one.

        The notes stay: in the middle of a book a model has to know the cast.
        """
        cleared = [page for page in pages if page in self.scripts]
        for page in cleared:
            del self.scripts[page]
        return cleared

    # The images, which only a model needs.

    @property
    def images(self) -> Path:
        return self.workspace / "pages"

    def page_image_path(self, page: int) -> str:
        return str(self.images / f"{page:04d}.jpg")

    def _image_files(self) -> list[Path]:
        return list(self.images.glob("*.jpg"))

    def detect_page_count(self) -> int:
        """Count the images. Only after an import: a book that is read can do without them."""
        self.page_count = len(self._image_files())
        return self.page_count

    def has_page_images(self) -> bool:
        return bool(self._image_files())

    def has_all_page_images(self) -> bool:
        return self.page_count > 0 and len(self._image_files()) >= self.page_count

    def page_images_size(self) -> int:
        """In bytes."""
        return sum(file.stat().st_size for file in self._image_files())

    def delete_page_images(self) -> None:
        shutil.rmtree(self.images, ignore_errors=True)

    # What the reader says of it.

    @property
    def _mark(self) -> Path:
        return self.workspace / "finished"

    @property
    def finished(self) -> bool:
        """Whether the reader has marked it as read. An empty file, since version 1.0."""
        return self._mark.exists()

    def set_finished(self, wanted: bool) -> bool:
        """Set the mark or take it away. Returns whether it is there now."""
        with contextlib.suppress(OSError):  # the answer says that it did not work
            if wanted:
                self._mark.touch()
            else:
                self._mark.unlink()
        return self.finished
