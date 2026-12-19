"""The sentence a voice says when the reader tries it."""

from pathlib import Path

import pytest

from core import app_settings
from core.speech import Choice, Sound, make_sample, sample_file, samples


@pytest.mark.parametrize(
    ("choice", "name"),
    [
        (Choice("kokoro", "es", "ef_dora", "some-tts", False), "kokoro-1.0-es-ef_dora.wav"),
        (Choice("gemini", "es", "Puck", "some-tts", True), "gemini-some-tts-Puck.wav"),
    ],
)
def test_each_voice_has_a_file_of_its_own(
    app_data: Path, monkeypatch: pytest.MonkeyPatch, choice: Choice, name: str
) -> None:
    asked: list[Choice] = []

    class StandIn:
        def __init__(self, choice: Choice, _settings: object) -> None:
            asked.append(choice)

        def sample(self) -> Sound:
            return Sound(b"\x00\x00", 8000)

    monkeypatch.setattr(samples, "chosen_voice", StandIn)
    assert not sample_file(choice).exists()
    make_sample(choice, app_settings.DEFAULTS)
    assert (sample_file(choice).name, asked) == (name, [choice])
    assert sample_file(choice).read_bytes().startswith(b"RIFF")
