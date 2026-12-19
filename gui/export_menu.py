"""Saving a book as audio, from the Export menu."""

import wx

from core import app_settings, tts
from core.services import api_keys
from core.texts import tr

from .file_types import file_type
from .messages import tell


def save_book_as_audio(parent, book, settings):
    """Ask where to save, then read the book aloud in its own window.

    Unlike the other formats this takes hours, so it never runs inline:
    the window reports progress and can be stopped.
    """
    from . import speech_window

    if not book.can_be_read():
        tell(parent, tr("export-book-has-no-processed-pages"), tr("common-save-as-audio"))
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
        tell(parent, tr("export-gemini-requires-gemini-api"), tr("common-save-as-audio"))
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
