"""Speaking with Kokoro. The model itself is not here: a stand-in hears what it is given."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from kokoro_onnx.tokenizer import Tokenizer

from core import app_settings
from core.languages import ORIGINAL
from core.services.errors import CancelledError
from core.speech import Choice, SpeechError, chosen_voice, kokoro
from core.speech.kokoro import LANGUAGES, language_for, short_enough

CHOICE = Choice("kokoro", "es", "ef_dora", "", False)


class Engine:
    """Speaks each sign of sound as one sample."""

    def __init__(self) -> None:
        self.tokenizer = Tokenizer()
        self.spoken: list[str] = []

    def create(self, sounds: str, **_how: Any) -> tuple[Any, int]:
        self.spoken.append(sounds)
        return np.full(len(sounds), 2.0, dtype=np.float32), 24_000


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> Engine:
    stand_in = Engine()
    monkeypatch.setattr(kokoro, "_engine", lambda: stand_in)
    monkeypatch.setattr(kokoro, "_espeak", lambda _tokenizer, text, _language: text)
    return stand_in


def speak(text: str, stopped: bool = False) -> Any:
    return chosen_voice(CHOICE, app_settings.DEFAULTS).speak(text, lambda: stopped)


def test_a_long_text_is_spoken_to_the_end(engine: Engine) -> None:
    text = "x" * 1200
    sound = speak(text)
    assert "".join(engine.spoken) == text
    assert max(map(len, engine.spoken)) <= 500
    # Louder than a file can hold is as loud as it can hold.
    assert sound == (b"\xff\x7f" * 1200, 24_000)


def test_sounds_are_cut_after_a_sentence_or_a_word() -> None:
    assert short_enough("  ") == []
    sentence = "a" * 298 + ". "
    assert short_enough(sentence * 2) == [sentence.strip()] * 2
    assert short_enough("word " * 101) == ["word " * 99 + "word", "word"]


def test_stopping_is_noticed_between_two_parts(engine: Engine) -> None:
    with pytest.raises(CancelledError):
        speak("A street.", stopped=True)
    assert engine.spoken == []


def test_what_goes_wrong_is_told(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SpeechError, match="did not generate any audio"):
        speak(" ")

    def broken(*_args: Any, **_how: Any) -> Any:
        raise RuntimeError("out of memory")

    monkeypatch.setattr(engine, "create", broken)
    with pytest.raises(SpeechError, match="could not generate the selected audio: out of memory"):
        speak("A street.")
    monkeypatch.setattr(kokoro, "_espeak", broken)
    with pytest.raises(SpeechError, match="could not prepare the selected text: out of memory"):
        speak("A street.")


def test_without_its_files_it_says_so(app_data: Path) -> None:
    with pytest.raises(SpeechError, match="have not been downloaded yet"):
        speak("A street.")


@pytest.mark.parametrize(
    ("line", "lines", "expected"),
    [
        (99, 400, 8000),  # a long one in large pieces
        (99, 40, 2000),  # a short one so that both workers have something to do
        (99, 20, 1500),  # but not smaller than this
        (99, 5, 8000),
        (20_000, 1, 8000),  # one line that is too long is cut
    ],
)
def test_the_size_of_a_piece_follows_the_length_of_the_text(
    line: int, lines: int, expected: int
) -> None:
    texts = ["a" * line] * lines
    found = chosen_voice(CHOICE, app_settings.DEFAULTS).split(texts)
    assert "".join(found).replace("\n", "") == "".join(texts)
    assert expected * 0.9 < len(found[0]) <= expected or len(found) == 1


def test_every_language_has_its_voices() -> None:
    voices = [voice for language in LANGUAGES.values() for voice in language.voices]
    assert (len(LANGUAGES), len(voices), len(set(voices))) == (8, 49, 49)
    assert all(language.voice in language.voices for language in LANGUAGES.values())
    assert {voice[1] for voice in voices} == {"f", "m"}
    assert kokoro.voice_label("af_heart") == "Heart — female"
    assert kokoro.voice_label("em_alex") == "Alex — male"
    assert app_settings.DEFAULTS["kokoro_language"] == kokoro.DEFAULT


@pytest.mark.parametrize(
    ("read_in", "spoken"),
    [
        ("English", "en-us"),
        ("en", "en-us"),
        ("en_GB", "en-gb"),
        ("Chinese (Traditional)", "zh"),
        ("zh-Hant", "zh"),
        ("French", "fr-fr"),
        ("fr", "fr-fr"),
        ("Portuguese", "pt-br"),
        ("Arabic", None),
        ("Japanese", None),
        (ORIGINAL, None),
    ],
)
def test_a_language_is_found_by_its_name_or_its_code(read_in: str, spoken: str | None) -> None:
    assert language_for(read_in) == spoken


@pytest.mark.parametrize(
    ("language", "text", "brackets"),
    [
        ("es", "Ben (que) calla.", 1),
        # eSpeak writes (en) where it goes into English, and (fr) where it comes back.
        ("fr-fr", "Un sweat-shirt.", 0),
    ],
)
def test_no_mark_of_a_language_is_said_aloud(language: str, text: str, brackets: int) -> None:
    assert kokoro._sounds(Engine(), text, language).count("(") == brackets


def test_the_packaged_app_can_write_sounds() -> None:
    found = kokoro.self_test()
    assert (found["English"], found["Chinese"]) > (0, 0)
