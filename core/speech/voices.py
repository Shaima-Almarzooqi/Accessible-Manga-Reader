"""What the app asks of a voice, whoever speaks, and which one the reader chose."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from core.texts import tr

from .audio import Sound

Stopped = Callable[[], bool]


class SpeechError(Exception):
    """Nothing can be read aloud, or not all of it. The message is meant for the reader."""


class Voice(ABC):
    """workers: how many pieces it speaks at the same time.
    starting: what the reader hears before the first piece is done."""

    workers = 1
    starting = tr("speech-starting-read")

    @abstractmethod
    def split(self, lines: list[str]) -> list[str]:
        """The pieces it wants to speak, in order."""

    @abstractmethod
    def speak(self, text: str, stopped: Stopped) -> Sound:
        """Raises SpeechError or ApiError, and CancelledError when the reader stopped it."""

    @abstractmethod
    def sample(self) -> Sound:
        """One sentence, to hear how it sounds."""


@dataclass(frozen=True)
class Choice:
    """What the reader chose in the window before the recording."""

    engine: str  # kokoro or gemini
    language: str  # of Kokoro; Gemini hears by itself which it is
    voice: str
    model: str  # of Gemini
    page_numbers: bool

    def remember(self, settings: dict[str, Any]) -> None:
        """Proposed again for the next book. Kokoro has a voice for every language."""
        settings |= {"tts_engine": self.engine, "say_page_numbers": self.page_numbers}
        if self.engine == "gemini":
            settings |= {"tts_voice": self.voice, "tts_model": self.model}
            return
        voices = settings["kokoro_voice_by_language"] | {self.language: self.voice}
        settings |= {
            "kokoro_language": self.language,
            "kokoro_voice": self.voice,
            "kokoro_voice_by_language": voices,
        }


def chosen_voice(
    choice: Choice, settings: Mapping[str, Any], on_wait: Callable[[float], None] | None = None
) -> Voice:
    """on_wait hears how many seconds a service has the app wait."""
    from .gemini import GeminiVoice
    from .kokoro import KokoroVoice

    if choice.engine == "kokoro":
        return KokoroVoice(choice.voice, choice.language)
    return GeminiVoice(choice.voice, choice.model, settings, on_wait)
