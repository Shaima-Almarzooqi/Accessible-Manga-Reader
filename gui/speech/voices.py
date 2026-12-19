"""Choosing who reads aloud."""

from collections.abc import Callable

import wx

from core.app_settings import Settings
from core.languages import ORIGINAL
from core.library import Book
from core.services import catalog
from core.speech import Choice, gemini, kokoro
from core.texts import tr
from gui.fields import OneOf, labelled

ENGINES = {"kokoro": tr("audio-kokoro"), "gemini": tr("audio-gemini")}


class VoiceChoice:
    """Kokoro or Gemini, and one of its voices. Only Kokoro has to be told the language, and
    only Gemini has several models: what the other does not need is hidden."""

    def __init__(
        self,
        panel: wx.Panel,
        sizer: wx.Sizer,
        book: Book,
        settings: Settings,
        on_change: Callable[[], object],
    ) -> None:
        self.sizer, self.settings, self.on_change = sizer, settings, on_change
        self._engine = wx.RadioBox(
            panel,
            label=tr("audio-read-with"),
            choices=list(ENGINES.values()),
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        self._engine.SetSelection(list(ENGINES).index(settings["tts_engine"]))
        self._engine.Bind(wx.EVT_RADIOBOX, self._on_choice)
        sizer.Add(self._engine, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self._explain(panel, sizer)
        labels = {code: language.label for code, language in kokoro.LANGUAGES.items()}
        name = book.output_language or settings["output_language"]
        of_the_book = kokoro.language_for(name)
        language = of_the_book or settings["kokoro_language"]
        # Of a comic that keeps its own language, nobody knows which that is.
        self._unspoken = "" if of_the_book or name == ORIGINAL else name
        self._language = labelled(
            panel,
            sizer,
            tr("audio-language"),
            lambda parent: OneOf(parent, labels, language),
        )
        self._language.Bind(wx.EVT_CHOICE, self._on_choice)
        # A list, because a screen reader says each voice as the arrows reach it.
        self.list = labelled(
            panel, sizer, tr("audio-voice"), lambda parent: wx.ListBox(parent, size=(340, 145))
        )
        models = {name: name for name in catalog.SPEECH.suggested}
        self._model = labelled(
            panel,
            sizer,
            tr("audio-voice-model"),
            lambda parent: OneOf(parent, models, settings["tts_model"]),
        )
        self.show()

    @staticmethod
    def _explain(panel: wx.Panel, sizer: wx.Sizer) -> None:
        box = wx.StaticBoxSizer(wx.VERTICAL, panel, tr("audio-about-options"))
        text = wx.StaticText(box.GetStaticBox(), label=tr("audio-kokoro-generates-audio-on"))
        text.Wrap(500)
        box.Add(text, 0, wx.ALL, 8)
        sizer.Add(box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

    @property
    def engine(self) -> str:
        return list(ENGINES)[self._engine.GetSelection()]

    @property
    def unspoken(self) -> str:
        """The language of the book, when the one who reads does not speak it."""
        return self._unspoken if self.engine == "kokoro" else ""

    def chosen(self, page_numbers: bool) -> Choice:
        return Choice(
            engine=self.engine,
            language=self._language.value,
            voice=self._voices[self.list.GetSelection()],
            model=self._model.value,
            page_numbers=page_numbers,
        )

    def show(self) -> None:
        """What there is to choose, starting at the voice that was chosen before."""
        here = self.engine == "kokoro"
        if here:
            language = kokoro.LANGUAGES[self._language.value]
            labels = {voice: kokoro.voice_label(voice) for voice in language.voices}
            before = self.settings["kokoro_voice_by_language"]
            wanted = before.get(self._language.value, language.voice)
        else:
            labels = {name: f"{name}, {note}" for name, note in gemini.VOICES.items()}
            wanted = self.settings["tts_voice"]
        self._voices = list(labels)
        self.list.Set(list(labels.values()))
        self.list.SetSelection(self._voices.index(wanted) if wanted in labels else 0)
        for field, needed in ((self._language, here), (self._model, not here)):
            self.sizer.Show(field.GetContainingSizer(), needed)

    def _on_choice(self, event: wx.CommandEvent) -> None:
        self.show()
        self.on_change()
        event.Skip()
