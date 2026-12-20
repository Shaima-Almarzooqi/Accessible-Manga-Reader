"""The voices of Kokoro, which speak on this computer."""

import os
import threading
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from core import data
from core.services.errors import CancelledError
from core.texts import tr

from . import kokoro_files
from .audio import Sound
from .text import pieces, shortened
from .voices import SpeechError, Stopped, Voice

_DATA = data.load("speech")["kokoro"]
DEFAULT: str = _DATA["default"]


@dataclass(frozen=True)
class Language:
    label: str
    espeak: str
    books: list[str]
    voice: str
    voices: list[str]
    sample: str


LANGUAGES: dict[str, Language] = {
    code: Language(**entry | {"label": tr(entry["label"])})
    for code, entry in _DATA["languages"].items()
}

# In characters. Large, because all that is spoken before a stop can be kept, and small enough to
# have something to stop between. A short text is divided until every worker has some.
_PIECE, _SMALLEST_PIECE = 8000, 1500
# In signs of sound. Kokoro leaves out what comes after 510 without a word.
_LONGEST = 500


def voice_label(voice: str) -> str:
    """ "af_heart" is American, female, Heart."""
    kind, name = voice.split("_", 1)
    return tr("voice-female" if kind[1] == "f" else "voice-male", name=name.title())


def language_for(name: str) -> str | None:
    """The one to speak when a book is in this language. None when Kokoro does not speak it."""
    name = name.strip().lower().replace("_", "-")
    for code, language in LANGUAGES.items():
        if name == code or name in language.books:
            return code
    same = (code for code in LANGUAGES if code.split("-")[0] == name.split("-")[0])
    return next(same, None)


class KokoroVoice(Voice):
    workers = 2
    starting = tr("speech-getting-ready-read")

    def __init__(self, voice: str, language: str) -> None:
        self.voice, self.language = voice, language

    def split(self, lines: list[str]) -> list[str]:
        size = sum(len(line) + 1 for line in lines)
        share = -(-size // self.workers) if size > _SMALLEST_PIECE else _PIECE
        limit = max(_SMALLEST_PIECE, min(_PIECE, share))
        return pieces([short for line in lines for short in shortened(line, limit)], limit)

    def speak(self, text: str, stopped: Stopped) -> Sound:
        engine = _engine()
        sounds = _sounds(engine, text, self.language)
        try:
            import numpy as np

            spoken, rate = [], 0
            for part in short_enough(sounds):
                if stopped():
                    raise CancelledError
                samples, rate = engine.create(
                    part, voice=self.voice, speed=1.0, is_phonemes=True, trim=True
                )
                spoken.append(samples)
            if not spoken:
                raise SpeechError(tr("speech-kokoro-did-not-generate"))
            loud = np.clip(np.concatenate(spoken), -1.0, 1.0) * 32767
            return Sound(loud.astype("<i2").tobytes(), int(rate))
        except (CancelledError, SpeechError):
            raise
        except Exception as error:
            raise SpeechError(
                tr("speech-kokoro-could-not-generate-selected", error=error)
            ) from error

    def sample(self) -> Sound:
        return self.speak(LANGUAGES[self.language].sample, lambda: False)


_loading = threading.Lock()
_writing_out = threading.Lock()


@cache
def _load() -> Any:
    import onnxruntime
    from kokoro_onnx import Kokoro

    options = onnxruntime.SessionOptions()
    # By itself it takes every core, which was a lot slower on Windows for ARM.
    options.intra_op_num_threads = min(4, os.cpu_count() or 1)
    options.inter_op_num_threads = 1
    options.execution_mode = onnxruntime.ExecutionMode.ORT_SEQUENTIAL
    options.graph_optimization_level = onnxruntime.GraphOptimizationLevel.ORT_ENABLE_ALL
    model, voices = (str(kokoro_files.folder() / file.name) for file in kokoro_files.FILES)
    session = onnxruntime.InferenceSession(
        model, sess_options=options, providers=["CPUExecutionProvider"]
    )
    return Kokoro.from_session(session, voices)


def _engine() -> Any:
    """Loaded once, since that takes seconds."""
    if not kokoro_files.are_there():
        raise SpeechError(tr("speech-kokoros-model-files-have"))
    with _loading:
        try:
            return _load()
        except Exception as error:
            raise SpeechError(tr("speech-kokoro-could-not-load", error=error)) from error


@cache
def _chinese() -> Any:
    from misaki import zh

    return zh.ZHG2P()  # type: ignore[no-untyped-call]


def _sounds(engine: Any, text: str, language: str) -> str:
    """The text written out in signs of sound. Not two at a time: eSpeak cannot do that."""
    with _writing_out:
        try:
            if language == "zh":
                return str(_chinese()(text)[0])
            return _espeak(engine.tokenizer, text, LANGUAGES[language].espeak)
        except Exception as error:
            raise SpeechError(tr("speech-kokoro-could-not-prepare", error=error)) from error


def _espeak(tokenizer: Any, text: str, language: str) -> str:
    """As the tokenizer of Kokoro does it, but without the marks around a word of another
    language. It leaves them in, and Kokoro says them: "en", a name, and then "fr"."""
    from phonemizer import phonemize

    sounds = phonemize(
        tokenizer.normalize_text(text),
        language,
        preserve_punctuation=True,
        with_stress=True,
        language_switch="remove-flags",
    )
    return "".join(sign for sign in sounds if sign in tokenizer.vocab).strip()


def short_enough(sounds: str) -> list[str]:
    """In parts that Kokoro speaks to the end, cut after a sentence or a word when there is one."""
    left, parts = sounds.strip(), []
    while len(left) > _LONGEST:
        cuts = [left.rfind(sign, _LONGEST // 2, _LONGEST) for sign in ".!?;:,。！？ "]
        cut = max(cuts) + 1 or _LONGEST
        parts.append(left[:cut].strip())
        left = left[cut:].strip()
    return [part for part in (*parts, left) if part]


def self_test() -> dict[str, object]:
    """For the packaged app: everything is there except the files that are downloaded."""
    import espeakng_loader
    import onnxruntime
    from kokoro_onnx.tokenizer import Tokenizer

    english = _espeak(Tokenizer(), "Packaged speech test.", "en-us")
    chinese = _chinese()(LANGUAGES["zh"].sample)[0]
    if not (english and chinese):
        raise SpeechError(f"no sounds: English {english!r}, Chinese {chinese!r}")
    return {
        "onnxruntime": onnxruntime.__version__,
        "espeak": Path(espeakng_loader.get_library_path()).name,
        "English": len(english),
        "Chinese": len(chinese),
    }
