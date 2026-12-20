"""What the reader chose, kept for the next book."""

import copy
from typing import Any

from core import app_settings
from core.speech import Choice


def after(*choices: Choice) -> dict[str, Any]:
    """The settings that are different from those of a new reader."""
    settings = copy.deepcopy(app_settings.DEFAULTS)
    for choice in choices:
        choice.remember(settings)
    defaults: dict[str, Any] = {**app_settings.DEFAULTS}
    return {key: value for key, value in settings.items() if value != defaults[key]}


def test_kokoro_remembers_a_voice_for_every_language() -> None:
    assert after(
        Choice("kokoro", "es", "em_alex", "unused", True),
        Choice("kokoro", "ja", "jm_kumo", "unused", False),
    ) == {
        "kokoro_language": "ja",
        "kokoro_voice_by_language": {"es": "em_alex", "ja": "jm_kumo"},
    }


def test_gemini_remembers_its_voice_and_model() -> None:
    assert after(Choice("gemini", "es", "Puck", "another-tts", True)) == {
        "tts_engine": "gemini",
        "tts_voice": "Puck",
        "tts_model": "another-tts",
        "say_page_numbers": True,
    }
