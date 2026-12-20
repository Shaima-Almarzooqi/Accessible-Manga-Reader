"""Reading a book aloud into an MP3: by Gemini, or by Kokoro on this computer."""

from .audio import Sound
from .recording import Progress, Saved, record
from .samples import make_sample, sample_file
from .text import expected_seconds, lines_to_read
from .voices import Choice, SpeechError, Voice, chosen_voice, last_choice, unspoken

__all__ = [
    "Choice",
    "Progress",
    "Saved",
    "Sound",
    "SpeechError",
    "Voice",
    "chosen_voice",
    "expected_seconds",
    "last_choice",
    "lines_to_read",
    "make_sample",
    "record",
    "sample_file",
    "unspoken",
]
