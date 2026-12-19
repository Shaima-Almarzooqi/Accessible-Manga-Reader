"""Sound as it comes from a voice, and as a file."""

import io
import wave
from typing import NamedTuple

_WIDTH = 2  # bytes per sample
_BITRATE = 64
_QUALITY = 5  # of 2 to 9: good enough for speech, and quick


class Sound(NamedTuple):
    """One channel of 16-bit samples, without a header."""

    samples: bytes
    rate: int

    @property
    def seconds(self) -> float:
        return len(self.samples) / (self.rate * _WIDTH)


def to_wav(sound: Sound) -> bytes:
    """Windows plays this by itself, which it does not do with every MP3."""
    file = io.BytesIO()
    with wave.open(file, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(_WIDTH)
        writer.setframerate(sound.rate)
        writer.writeframes(sound.samples)
    return file.getvalue()


class Mp3:
    """An MP3 in the making. Four hours of speech are 700 MB of samples, so it goes to disk a
    piece at a time."""

    def __init__(self, rate: int) -> None:
        import lameenc

        self.rate = rate
        self.seconds = 0.0
        self._encoder = lameenc.Encoder()
        self._encoder.set_bit_rate(_BITRATE)
        self._encoder.set_in_sample_rate(rate)
        self._encoder.set_channels(1)
        self._encoder.set_quality(_QUALITY)

    def add(self, sound: Sound) -> bytes:
        self.seconds += sound.seconds
        return bytes(self._encoder.encode(sound.samples))

    def end(self) -> bytes:
        return bytes(self._encoder.flush())
