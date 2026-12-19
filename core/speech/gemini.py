"""The voices of Gemini. Asked the way its other models are, so limits, keys and trouble on their
side are dealt with in one place: core/services."""

import base64
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from core import data
from core.services import api_keys, catalog
from core.services.client import Patience
from core.services.content import Block
from core.services.errors import TryAgainError
from core.services.gemini import GeminiClient
from core.services.rotation import RotatingClient
from core.texts import tr

from .audio import Sound
from .text import pieces
from .voices import SpeechError, Stopped, Voice

_DATA = data.load("speech")["gemini"]
DEFAULT: str = _DATA["default"]
# The name of each, and what Google says of it.
VOICES: dict[str, str] = {name: tr(said) for name, said in _DATA["voices"].items()}

_RATE = 24_000
# Some four minutes of speech. Google says that a voice drifts when it goes on for longer.
_PIECE = 3200
# A key without payment may ask only a few times a minute, so the first wait is a long one.
_PATIENCE = Patience(attempts=6, first_wait=20)


class _SpeakingClient(GeminiClient):
    """Sound comes back as text, so the loop of the other clients does for this one."""

    voice = DEFAULT

    def payload(self, _system_prompt: str, content: Sequence[Block]) -> dict[str, Any]:
        voice = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.voice}}}
        return {
            "contents": [{"parts": [{"text": block["text"]} for block in content]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": voice},
        }

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        for candidate in data.get("candidates") or []:
            for part in (candidate.get("content") or {}).get("parts") or []:
                if sound := (part.get("inlineData") or {}).get("data"):
                    return sound, False
        super().read_answer(data)  # tells when Google refuses, and asking again is no use
        # It writes instead of speaking now and then, says Google, and speaks when asked again.
        raise TryAgainError(tr("speech-gemini-sent-words-back"))


class GeminiVoice(Voice):
    def __init__(
        self,
        voice: str,
        model: str,
        settings: Mapping[str, Any],
        on_wait: Callable[[float], None] | None = None,
    ) -> None:
        keys = api_keys.for_service(settings, "gemini")
        if not keys:
            raise SpeechError(tr("speech-reading-book-aloud-uses"))
        service = catalog.SERVICES["gemini"]
        clients = [
            _SpeakingClient(service.name, service.address, key, model=model, patience=_PATIENCE)
            for key in keys
        ]
        for client in clients:
            client.voice = voice
            client.on_wait = on_wait
        self.client = RotatingClient(clients)

    def split(self, lines: list[str]) -> list[str]:
        return pieces(lines, _PIECE)

    def speak(self, text: str, stopped: Stopped) -> Sound:
        answer = self.client.request_scripts("", [{"type": "text", "text": text}], stopped)
        return Sound(base64.b64decode(answer), _RATE)

    def sample(self) -> Sound:
        for client in self.client.clients:
            # The reader is waiting for it, and can ask again.
            client.patience = Patience(attempts=1)
        return self.speak(tr("speech-how-i-sound-street"), lambda: False)
