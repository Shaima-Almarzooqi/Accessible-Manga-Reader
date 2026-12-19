"""Reading a book aloud into an MP3: by Gemini, or by Kokoro on this computer."""

from .audio import Sound
from .recording import Progress, record
from .text import lines_to_read
from .voices import Choice, SpeechError, Voice, chosen_voice

__all__ = [
    "Choice",
    "Progress",
    "Sound",
    "SpeechError",
    "Voice",
    "chosen_voice",
    "lines_to_read",
    "record",
]
