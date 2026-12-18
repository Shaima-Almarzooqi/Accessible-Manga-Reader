"""The Export menu, shared by the reader and the library.

Both windows offer the same formats, so the menu is built once here
rather than twice. Callers pass functions for the book and settings
because the two windows hold them differently: the reader always has one
book open, the library has whichever is selected at the moment the menu
is used.
"""

import os
from typing import NamedTuple

import wx

from core import app_settings, export, tts
from core.services import api_keys
from core.texts import tr

from .file_types import file_type


class Format(NamedTuple):
    """How the menu and the file window name a format."""

    label: str
    in_menu: str  # with a letter of its own within the menu
    files: str


FORMATS = {
    ".txt": Format(tr("export-text-file"), tr("export-text-file-button"), tr("export-text-files")),
    ".html": Format("HTML", tr("export-html"), tr("common-html-files")),
    ".epub": Format(tr("export-epub-book"), tr("export-epub-book-button"), tr("export-epub-files")),
    ".docx": Format(
        tr("export-word-document"), tr("export-word-document-button"), tr("export-word-files")
    ),
    ".pdf": Format("PDF", tr("export-pdf"), tr("export-pdf-files")),
}

# From when these were in the Book menu, for who is used to them.
_SHORTCUTS = {".txt": "\tCtrl+E", ".html": "\tCtrl+Shift+E"}


def save_book_as(parent, book, settings, extension):
    """Ask where to save, then write the book in one format."""
    label, _in_menu, files = FORMATS[extension]
    if book is None:
        return
    if book.processed_count() == 0:
        wx.MessageBox(
            tr("export-book-has-no-processed"),
            tr("export-export"),
            wx.OK | wx.ICON_INFORMATION,
            parent,
        )
        return
    dialog = wx.FileDialog(
        parent,
        tr("export-save-as", lower=label.lower()),
        defaultFile=(book.title or "book") + extension,
        wildcard=file_type(files, extension[1:]),
        style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
    )
    if dialog.ShowModal() != wx.ID_OK:
        dialog.Destroy()
        return
    path = dialog.GetPath()
    dialog.Destroy()
    if not path.lower().endswith(extension):
        path += extension
    try:
        export.WRITERS[extension](
            book,
            path,
            show_panel_labels=bool(settings.get("show_panel_labels", True)),
            # The book's own language when known: the setting may
            # have changed since it was processed.
            language=(
                getattr(book, "output_language", "") or settings.get("output_language", "English")
            ),
        )
    except ImportError:
        wx.MessageBox(
            tr("export-saving-as-not-available", label=label),
            tr("export-export"),
            wx.OK | wx.ICON_ERROR,
            parent,
        )
        return
    except Exception as error:
        wx.MessageBox(
            tr("common-could-not-save", error=error),
            tr("export-export"),
            wx.OK | wx.ICON_ERROR,
            parent,
        )
        return
    wx.MessageBox(
        tr("export-saved", basename=os.path.basename(path)),
        tr("export-export"),
        wx.OK | wx.ICON_INFORMATION,
        parent,
    )


def build_export_menu(frame, get_book, get_settings):
    """A menu with one entry per format, ready to be added as a submenu.

    get_book and get_settings are called when an item is chosen, not
    when the menu is built, so the library always exports whichever book
    is selected at that moment.
    """
    menu = wx.Menu()
    audio_item = None
    for extension in export.WRITERS:
        label, in_menu, _files = FORMATS[extension]
        text = in_menu + "..." + _SHORTCUTS.get(extension, "")
        item = menu.Append(wx.ID_ANY, text, tr("export-save-book-as", label=label))
        frame.Bind(
            wx.EVT_MENU,
            lambda event, chosen=extension: save_book_as(frame, get_book(), get_settings(), chosen),
            item,
        )
    audio_item = menu.Append(wx.ID_ANY, tr("export-audio-mp3"), tr("export-read-book-aloud-save"))
    frame.Bind(
        wx.EVT_MENU, lambda event: save_book_as_audio(frame, get_book(), get_settings()), audio_item
    )
    return menu


def save_book_as_audio(parent, book, settings):
    """Ask where to save, then read the book aloud in its own window.

    Unlike the other formats this takes hours, so it never runs inline:
    the window reports progress and can be stopped.
    """
    from . import speech_window

    if book is None:
        return
    if book.processed_count() == 0:
        wx.MessageBox(
            tr("export-book-has-no-processed-pages"),
            tr("common-save-as-audio"),
            wx.OK | wx.ICON_INFORMATION,
            parent,
        )
        return
    from . import audio_dialog

    chooser = audio_dialog.AudioOptionsDialog(parent, book, settings)
    proceed = chooser.ShowModal() == wx.ID_OK
    voice = chooser.chosen_voice()
    engine = chooser.chosen_engine()
    language = chooser.chosen_language()
    model = chooser.chosen_model()
    pages = chooser.chosen_pages()
    say_pages = chooser.says_page_numbers()
    suffix = chooser.range_label()
    chooser.Destroy()
    if not proceed:
        return
    if engine == tts.ENGINE_GEMINI and not api_keys.for_service(settings, "gemini"):
        wx.MessageBox(
            tr("export-gemini-requires-gemini-api"),
            tr("common-save-as-audio"),
            wx.OK | wx.ICON_INFORMATION,
            parent,
        )
        return
    # Remembered so the next book starts from the same choice.
    settings["tts_engine"] = engine
    settings["say_page_numbers"] = say_pages
    if engine == tts.ENGINE_KOKORO:
        settings["kokoro_language"] = language
        settings["kokoro_voice"] = voice
        remembered = dict(settings.get("kokoro_voice_by_language", {}))
        remembered[language] = voice
        settings["kokoro_voice_by_language"] = remembered
    else:
        settings["tts_voice"] = voice
        settings["tts_model"] = model

    app_settings.save(settings)

    dialog = wx.FileDialog(
        parent,
        tr("common-save-as-audio"),
        defaultFile=(book.title or "book") + suffix + ".mp3",
        wildcard=file_type(tr("export-mp3-files"), "mp3"),
        style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
    )
    if dialog.ShowModal() != wx.ID_OK:
        dialog.Destroy()
        return
    path = dialog.GetPath()
    dialog.Destroy()
    if not path.lower().endswith(".mp3"):
        path += ".mp3"
    speech_window.start_audio_export(parent, book, settings, path, pages=pages)
