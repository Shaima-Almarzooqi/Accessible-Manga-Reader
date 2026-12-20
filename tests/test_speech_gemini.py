"""Asking Gemini to speak. What goes wrong with keys and limits is in test_service_gemini.py."""

import base64

import pytest
import requests

from core import app_settings
from core.services import catalog
from core.services.errors import ApiError
from core.speech import Choice, SpeechError, chosen_voice, gemini

from .internet import Internet, refusal, reply

CHOICE = Choice("gemini", "en-us", "Puck", "gemini-3.8-flash-tts", False)


def spoken(samples: bytes) -> requests.Response:
    part = {"inlineData": {"data": base64.b64encode(samples).decode()}}
    return reply(body={"candidates": [{"content": {"parts": [part]}}]})


WORDS = reply(body={"candidates": [{"content": {"parts": [{"text": "Here it is:"}]}}]})


def settings(*keys: str) -> app_settings.Settings:
    return {**app_settings.DEFAULTS, "gemini_api_keys": list(keys)}


def test_the_chosen_voice_of_the_chosen_model_speaks(internet: Internet) -> None:
    internet.answers = [spoken(b"\x01\x00")]
    sound = chosen_voice(CHOICE, settings("key")).speak("A street.", lambda: False)
    assert sound == (b"\x01\x00", 24_000)
    ((url, headers, body),) = internet.asked
    assert url.endswith("/models/gemini-3.8-flash-tts:generateContent")
    assert headers["x-goog-api-key"] == "key"
    assert body == {
        "contents": [{"parts": [{"text": "A street."}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Puck"}}},
        },
    }


def test_words_instead_of_speech_are_asked_again(internet: Internet) -> None:
    internet.answers = [WORDS, spoken(b"\x01\x00")]
    waits: list[float] = []
    voice = chosen_voice(CHOICE, settings("key"), waits.append)
    assert voice.speak("A street.", lambda: False).samples == b"\x01\x00"
    assert waits == [20]


def test_the_reader_hears_how_long_google_has_us_wait(internet: Internet) -> None:
    internet.answers = [refusal(429, details=[{"retryDelay": "37s"}]), spoken(b"\x01\x00")]
    waits: list[float] = []
    chosen_voice(CHOICE, settings("key"), waits.append).speak("A street.", lambda: False)
    assert (waits, internet.waits) == ([37], [0, 37])


def test_another_key_goes_on_at_once(internet: Internet) -> None:
    internet.answers = [refusal(429), refusal(403), spoken(b"\x01\x00")]
    waits: list[float] = []
    voice = chosen_voice(CHOICE, settings("one", "two", "three"), waits.append)
    voice.speak("A street.", lambda: False)
    assert [headers["x-goog-api-key"] for _, headers, _ in internet.asked] == [
        "one",
        "two",
        "three",
    ]
    assert waits == []


def test_what_google_refuses_is_not_asked_again(internet: Internet) -> None:
    internet.answers = [reply(body={"promptFeedback": {"blockReason": "SAFETY"}})]
    with pytest.raises(ApiError, match="reason: SAFETY"):
        chosen_voice(CHOICE, settings("key")).speak("A street.", lambda: False)
    assert len(internet.asked) == 1


def test_a_sample_is_asked_once_because_the_reader_is_waiting(internet: Internet) -> None:
    internet.answers = [WORDS]
    with pytest.raises(ApiError, match="words back instead of speech"):
        chosen_voice(CHOICE, settings("key")).sample()
    assert (len(internet.asked), internet.waited) == (1, 0)


def test_without_a_key_the_reader_hears_where_it_goes() -> None:
    with pytest.raises(SpeechError, match="Gemini API key is needed in Settings"):
        chosen_voice(CHOICE, settings())


def test_a_piece_is_some_minutes_of_speech() -> None:
    lines = ["A line of narration about this panel."] * 200
    found = chosen_voice(CHOICE, settings("key")).split(lines)
    assert "\n".join(found).split("\n") == lines
    assert all(2000 < len(piece) < 3200 for piece in found[:-1])


def test_every_voice_says_what_it_sounds_like() -> None:
    assert len(gemini.VOICES) == 30
    assert all(gemini.VOICES.values())
    assert app_settings.DEFAULTS["tts_voice"] == gemini.DEFAULT
    assert gemini.DEFAULT in gemini.VOICES
    assert app_settings.DEFAULTS["tts_model"] in catalog.SPEECH.suggested
