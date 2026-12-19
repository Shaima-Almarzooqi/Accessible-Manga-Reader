"""Asks where to save a book, and saves it there."""

from dataclasses import dataclass
from pathlib import Path

import wx

from core import exporting
from core.app_settings import Settings
from core.library import Book
from core.texts import tr
from gui.file_types import file_type
from gui.messages import complain, tell


@dataclass(frozen=True)
class Format:
    """What a format is called: in a sentence, in the menu, and in the file window."""

    label: str
    in_menu: str
    files: str
    keys: str = ""


# By file ending, in the order of the menu.
FORMATS = {
    ".txt": Format(
        tr("export-text-file"), tr("export-text-file-button"), tr("export-text-files"), "Ctrl+E"
    ),
    ".html": Format("HTML", tr("export-html"), tr("common-html-files"), "Ctrl+Shift+E"),
    ".epub": Format(tr("export-epub-book"), tr("export-epub-book-button"), tr("export-epub-files")),
    ".docx": Format(
        tr("export-word-document"), tr("export-word-document-button"), tr("export-word-files")
    ),
    ".pdf": Format("PDF", tr("export-pdf"), tr("export-pdf-files")),
}


def ask_where(parent: wx.Window, question: str, name: str, files: str) -> Path | None:
    """name is what is proposed, with the ending that the file always gets."""
    ending = Path(name).suffix
    dialog = wx.FileDialog(
        parent,
        question,
        defaultFile=name,
        wildcard=file_type(files, ending[1:]),
        style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
    )
    chosen = dialog.GetPath() if dialog.ShowModal() == wx.ID_OK else ""
    dialog.Destroy()
    if not chosen:
        return None
    return Path(chosen if chosen.lower().endswith(ending) else chosen + ending)


def save_as(parent: wx.Window, book: Book, settings: Settings, ending: str) -> None:
    title, kind = tr("export-export"), FORMATS[ending]
    if not book.can_be_read():
        tell(parent, tr("export-book-has-no-processed"), title)
        return
    question = tr("export-save-as", lower=kind.label.lower())
    path = ask_where(parent, question, f"{book.title or 'book'}{ending}", kind.files)
    if not path:
        return
    # The language it was read in, when that is known: the setting can be another by now.
    language = book.output_language or settings["output_language"]
    try:
        exporting.save(book, path, settings["show_panel_labels"], language)
    except Exception as error:  # noqa: BLE001 it is in the log, and the reader has to hear it
        complain(parent, tr("common-could-not-save", error=error), title)
    else:
        tell(parent, tr("export-saved", basename=path.name), title)
