"""The sentence a voice says when the reader tries it. Kept, so a second time is free."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from core import config

from . import kokoro_files
from .audio import to_wav
from .voices import Choice, chosen_voice


def sample_file(choice: Choice) -> Path:
    """Where it is, or where make_sample puts it."""
    folder = config.data_dir() / "voice-samples"
    folder.mkdir(exist_ok=True)
    kokoro = f"{kokoro_files.VERSION}-{choice.language}"
    speaker = kokoro if choice.engine == "kokoro" else choice.model
    return folder / f"{choice.engine}-{speaker}-{choice.voice}.wav"


def make_sample(choice: Choice, settings: Mapping[str, Any]) -> None:
    """Raises SpeechError or ApiError."""
    sample_file(choice).write_bytes(to_wav(chosen_voice(choice, settings).sample()))
