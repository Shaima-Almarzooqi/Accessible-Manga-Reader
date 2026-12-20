"""Sound as a file."""

import io
import wave

import pytest

from core.speech.audio import Mp3, Sound, to_wav

SECOND = Sound(b"\x00\x00" * 24_000, 24_000)


def test_windows_gets_a_file_that_says_how_fast_to_play_it() -> None:
    with wave.open(io.BytesIO(to_wav(SECOND))) as file:
        assert (file.getframerate(), file.getnchannels(), file.getsampwidth()) == (24_000, 1, 2)
        assert file.readframes(file.getnframes()) == SECOND.samples


def test_an_mp3_is_a_lot_smaller_than_the_samples() -> None:
    mp3 = Mp3(SECOND.rate)
    file = mp3.add(SECOND) + mp3.add(SECOND) + mp3.end()
    assert file[0] == 0xFF  # how every frame of an MP3 begins
    assert len(file) < len(SECOND.samples) / 2
    assert mp3.seconds == pytest.approx(2)
