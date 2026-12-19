"""What is settled before a book is read aloud: which pages, and in which voice."""

from collections.abc import Callable

import wx

from core import app_settings
from core.app_settings import Settings
from core.library import Book, current_page_of
from core.services import api_keys
from core.speech import Choice, lines_to_read
from core.texts import tr
from gui.bases import Dialog
from gui.file_types import ask_where
from gui.messages import tell
from gui.page_choice import PageChoice

from .download import KokoroDownload
from .durations import duration
from .recording import RecordingWindow
from .sample import Sample
from .voices import VoiceChoice

# Close enough to the pace of a voice for a guess beforehand.
_WORDS_PER_MINUTE = 150


class AudioOptionsDialog(Dialog):
    """Says how long the recording becomes, and lets the reader hear a voice."""

    def __init__(self, parent: wx.Window | None, book: Book, settings: Settings) -> None:
        super().__init__(parent, title=tr("common-save-as-audio"))
        self.book, self.settings = book, settings
        self.panel = panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.AddSpacer(10)
        scopes = {"whole": tr("common-whole-book"), "range": tr("common-page-range")}
        here = current_page_of(book, parent)
        self.pages = PageChoice(
            panel, sizer, tr("audio-pages-read"), scopes, book, here, self._estimate
        )
        self.page_numbers = wx.CheckBox(panel, label=tr("audio-say-page-number-before"))
        self.page_numbers.SetValue(settings["say_page_numbers"])
        self.page_numbers.Bind(wx.EVT_CHECKBOX, lambda _event: self._estimate())
        sizer.Add(self.page_numbers, 0, wx.LEFT | wx.BOTTOM, 10)
        self.length = wx.StaticText(panel)
        sizer.Add(self.length, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.voice = VoiceChoice(panel, sizer, book, settings, self._on_voice)
        self.files = KokoroDownload(self, panel, sizer, self._on_busy)
        self.sample = Sample(self, panel, settings, self._play_sample)
        sizer.Add(self.sample.button, 0, wx.LEFT | wx.TOP, 10)
        self.lay_out(panel, sizer, self.accept, ok_label=tr("audio-save-as-audio"))
        self._on_voice()
        self.pages.box.SetFocus()

    # What the reader chose.

    @property
    def choice(self) -> Choice:
        return self.voice.chosen(self.page_numbers.GetValue())

    @property
    def lines(self) -> list[str]:
        labels, numbers = self.settings["show_panel_labels"], self.page_numbers.GetValue()
        return lines_to_read(self.book, labels, self.pages.pages, numbers)

    @property
    def file_name(self) -> str:
        """What is proposed, with the pages when it is not the whole book."""
        pages, name = self.pages.pages, self.book.title or "book"
        if self.pages.scope == "range":
            first, last = pages[0], pages[-1]
            part = tr("audio-pages", first=first, last=last)
            name += " " + (part if last > first else tr("audio-page", first=first))
        return f"{name}.mp3"

    # What the window does.

    def _estimate(self) -> None:
        words = sum(len(line.split()) for line in self.lines)
        length = duration(60 * words / _WORDS_PER_MINUTE)
        if not words:
            said = tr("audio-nothing-processed-range-yet")
        elif self.voice.engine == "kokoro":
            said = tr("audio-audio-kokoro-generates-on", length=length)
        else:
            said = tr("audio-audio-gemini-generates-through", length=length)
        self.length.SetLabel(said)

    def _on_voice(self) -> None:
        self.files.show(self.voice.engine == "kokoro")
        self._estimate()
        self.panel.Layout()
        self.Fit()

    def _on_busy(self, busy: bool) -> None:
        """While Kokoro comes in, that can be stopped or the window closed, and nothing else."""
        stays = (self.files.button, self.files.log, self.FindWindow(wx.ID_CANCEL))
        for control in self.panel.GetChildren():
            if control not in stays:
                control.Enable(not busy)
        if not busy:
            self.voice.list.SetFocus()  # the log, where the reader was, goes
        self._on_voice()

    def _after_kokoro(self, work: Callable[[], object]) -> None:
        if self.voice.engine == "kokoro":
            self.files.before(work)
        else:
            work()

    def _play_sample(self) -> None:
        def play() -> None:
            # Then another voice is one arrow away. And first, because the button is disabled
            # for a while: Windows would take the focus from it to another.
            self.voice.list.SetFocus()
            self.sample.play(self.choice)

        self._after_kokoro(play)

    def accept(self) -> None:
        """What is missing is told while something else can still be chosen."""
        title = tr("common-save-as-audio")
        if not self.lines:
            tell(self, tr("speech-there-no-processed-pages"), title)
        elif self.voice.engine == "gemini" and not api_keys.for_service(self.settings, "gemini"):
            tell(self, tr("export-gemini-requires-gemini-api"), title)
        else:
            self._after_kokoro(lambda: self.EndModal(wx.ID_OK))

    def EndModal(self, code: int) -> None:
        self.files.stop()
        super().EndModal(code)


def save_as_audio(parent: wx.Window, book: Book, settings: Settings) -> None:
    """Ask what and where, then record it in a window of its own."""
    title = tr("common-save-as-audio")
    if not book.can_be_read():
        tell(parent, tr("export-book-has-no-processed-pages"), title)
        return
    dialog = AudioOptionsDialog(parent, book, settings)
    accepted = dialog.ShowModal() == wx.ID_OK
    choice, lines, name = dialog.choice, dialog.lines, dialog.file_name
    dialog.Destroy()
    if not accepted:
        return
    choice.remember(settings)  # for the next book
    app_settings.save(settings)
    if path := ask_where(parent, title, name, tr("export-mp3-files")):
        RecordingWindow(parent, book, settings, choice, lines, path).Show()
