"""Hearing how a voice sounds."""

import threading
from collections.abc import Callable
from pathlib import Path

import wx
import wx.adv

from core import diagnostics
from core.app_settings import Settings
from core.speech import Choice, make_sample, sample_file
from core.texts import tr
from gui.bases import Dialog, post
from gui.fields import button
from gui.messages import tell


class Sample:
    """A button that has a voice say one sentence. The first time that takes a while."""

    def __init__(
        self,
        window: Dialog,
        panel: wx.Panel,
        settings: Settings,
        say: Callable[[str], None],
        press: Callable[[], None],
    ) -> None:
        self.window, self.settings, self.say = window, settings, say
        self.button = button(panel, tr("audio-play-sample"), press)
        self._sound: wx.adv.Sound | None = None  # what is gone is not heard to the end

    def play(self, choice: Choice) -> None:
        file = sample_file(choice)
        if file.exists():
            self._play(file, choice.voice)
            return
        self.button.SetLabel(tr("audio-generating-sample"))
        self.button.Enable(False)
        self.say(tr("audio-generating-sample-of", voice=choice.voice))
        threading.Thread(target=self._make, args=(choice,), daemon=True).start()

    def _make(self, choice: Choice) -> None:
        """On the thread."""
        problem = ""
        try:
            make_sample(choice, self.settings)
        except Exception as error:  # noqa: BLE001 whatever it was, the reader is waiting
            diagnostics.failure("audio", "no sample", error)
            problem = str(error)
        post(self.window, self._on_made, choice, problem)

    def _on_made(self, choice: Choice, problem: str) -> None:
        self.button.SetLabel(tr("audio-play-sample"))
        self.button.Enable(True)
        if not problem:
            self._play(sample_file(choice), choice.voice)
            return
        self.say(tr("audio-could-not-play-sample"))
        service = choice.engine.title()
        text = tr("audio-could-not-generate-sample", service=service, error=problem)
        tell(self.window, text, tr("audio-play-sample-title"))

    def _play(self, file: Path, voice: str) -> None:
        self._sound = wx.adv.Sound(str(file))
        if self._sound.IsOk():
            self._sound.Play(wx.adv.SOUND_ASYNC)
            self.say(tr("audio-playing", voice_name=voice))
            return
        self.say(tr("audio-sample-could-not-played"))
        text = tr("audio-sample-could-not-played-on")
        tell(self.window, text, tr("audio-play-sample-title"))
