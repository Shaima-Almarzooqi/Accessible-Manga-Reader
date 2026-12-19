"""Putting books in the library: archives, PDFs, folders and loose images."""

import threading
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import wx

from core import extract, library
from core.texts import tr
from gui.file_types import COMICS, IMAGES
from gui.messages import ask, complain, tell

if TYPE_CHECKING:
    from .window import MainFrame


class Source(NamedTuple):
    """What becomes one book."""

    files: str | list[str]
    title: str
    kind: str  # as Book.source_kind

    @property
    def name(self) -> str:
        """The same for the same files, so a book is recognised when it comes again."""
        return self.files if isinstance(self.files, str) else "|".join(sorted(self.files))


def archive(path: str) -> Source:
    kind = "pdf" if path.lower().endswith(".pdf") else "book"
    return Source(path, Path(path).stem or tr("common-book"), kind)


def folder(path: str) -> Source:
    return Source(path, Path(path).name or tr("library-folder"), "folder")


def loose_images(paths: list[str]) -> Source:
    return Source(paths, Path(paths[0]).parent.name or tr("library-image-batch"), "images")


class Result(NamedTuple):
    """What came of one import."""

    title: str
    pages: int = 0
    error: str = ""
    was_there: bool = False


def summary(results: list[Result]) -> str:
    """One report for several books: how many first, names only of what went wrong."""
    failed = [result for result in results if result.error]
    already = sum(result.was_there for result in results)
    imported = len(results) - len(failed) - already
    lines = []
    if imported:
        lines.append(tr("library-imported", imported=imported))
    if already:
        lines.append(tr("library-already-your-library", already=already))
    if failed:
        lines.append(tr("library-could-not-imported", failed=len(failed)))
        lines += [f"  {result.title} ({result.error})" for result in failed]
    if imported:
        lines += ["", tr("library-select-book-choose-process")]
    return "\n".join(lines)


class Importing:
    """The import commands of the File menu.

    A series usually comes as an archive or a folder per chapter, so several can be
    chosen, and each becomes a book.
    """

    def __init__(self, window: "MainFrame") -> None:
        self.window = window

    def archives(self) -> None:
        paths = self._choose_files(tr("library-import-archive-or-pdf-title"), COMICS)
        self._add_each([archive(path) for path in sorted(paths)])

    def folders(self) -> None:
        dialog = wx.DirDialog(
            self.window,
            tr("library-import-folder-images-title"),
            style=wx.DD_DEFAULT_STYLE | wx.DD_MULTIPLE,
        )
        self._add_each([folder(path) for path in sorted(_chosen(dialog))])

    def images(self) -> None:
        paths = self._choose_files(tr("library-import-image-files-select"), IMAGES)
        if paths:
            self._add_one(loose_images(paths))

    def _choose_files(self, title: str, wildcard: str) -> list[str]:
        style = wx.FD_OPEN | wx.FD_FILE_MUST_EXIST | wx.FD_MULTIPLE
        return _chosen(wx.FileDialog(self.window, title, wildcard=wildcard, style=style))

    def _add_each(self, sources: list[Source]) -> None:
        if len(sources) == 1:
            self._add_one(sources[0])
        elif sources:
            results = [self._add(source) for source in sources]
            tell(self.window, summary(results), tr("library-import"))

    def _add_one(self, source: Source) -> None:
        result = self._add(source)
        if result.was_there:
            tell(
                self.window, tr("library-book-already-your-library"), tr("library-already-imported")
            )
        elif result.error:
            complain(
                self.window, tr("library-import-failed", error=result.error), tr("library-import")
            )
        elif ask(
            self.window,
            tr("library-imported-pages-process-book", count=result.pages),
            tr("library-import-complete"),
        ):
            self.window.reading.process()

    def _add(self, source: Source) -> Result:
        """Make it a book, unless it is one already. Says nothing: that is for who asked."""
        book = library.create_book(
            extract.book_id_for_source(source.name), source.title, source.name, source.kind
        )
        was_there = book.detect_page_count() > 0
        if not was_there:
            unpacking = Unpacking(self.window, source, book)
            if unpacking.error:
                return Result(source.title, error=unpacking.error)
            book.detect_page_count()
        book.save()
        self.window.book_list.reload(select=book)
        return Result(source.title, pages=book.page_count, was_there=was_there)


class Unpacking:
    """Copies the pages into a book on a thread, behind a window that shows how far it is."""

    def __init__(self, window: "MainFrame", source: Source, book: library.Book) -> None:
        self.error = ""
        self.done, self.total = 0, 1
        progress = wx.ProgressDialog(
            tr("library-importing"),
            tr("library-importing-button", title=source.title),
            maximum=100,
            parent=window,
            style=wx.PD_APP_MODAL | wx.PD_AUTO_HIDE,
        )
        settings = window.settings
        size, quality = settings["image_max_dimension"], settings["image_jpeg_quality"]
        thread = threading.Thread(
            target=self._work, args=(source.files, str(book.workspace), size, quality), daemon=True
        )
        thread.start()
        while thread.is_alive():
            wx.MilliSleep(100)
            progress.Update(
                min(99, self.done * 100 // self.total),
                tr("library-importing-page", done=self.done, total=self.total),
            )
            wx.GetApp().Yield()
        progress.Update(100)
        progress.Destroy()

    def _work(self, files: str | list[str], workspace: str, size: int, quality: int) -> None:
        try:
            extract.extract_source(files, workspace, size, quality, progress=self._count)
        except Exception as error:  # noqa: BLE001 the reader hears it, and extract has logged it
            self.error = str(error)

    def _count(self, done: int, total: int) -> None:
        self.done, self.total = done, max(1, total)


def _chosen(dialog: wx.FileDialog | wx.DirDialog) -> list[str]:
    paths = list(dialog.GetPaths()) if dialog.ShowModal() == wx.ID_OK else []
    dialog.Destroy()
    return paths
