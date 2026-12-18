import json
from pathlib import Path
from typing import Any

import pytest

from core import app_settings
from core.services import catalog


@pytest.fixture(autouse=True)
def own_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))


def load(saved: dict[str, Any]) -> app_settings.Settings:
    """What the app starts with when this is what the file holds."""
    app_settings.path().write_text(json.dumps(saved), encoding="utf-8")
    return app_settings.load()


def test_what_is_not_saved_has_its_default() -> None:
    settings = load({"verbosity": "concise"})
    assert settings == {**app_settings.DEFAULTS, "verbosity": "concise"}


@pytest.mark.parametrize("content", ["{ this is not json", "[]", ""])
def test_a_broken_file_gives_the_defaults(content: str) -> None:
    app_settings.path().write_text(content, encoding="utf-8")
    assert app_settings.load() == app_settings.DEFAULTS


def test_what_is_saved_comes_back() -> None:
    settings = app_settings.load()
    settings["converted_pages_one_page"] = False
    settings["custom_prompts"]["manga"] = "Ça va"
    app_settings.save(settings)
    assert app_settings.load() == settings


def test_changing_settings_leaves_the_defaults_alone() -> None:
    settings = app_settings.load()
    settings["custom_prompts"]["manga"] = "changed"
    settings["gemini_api_keys"].append("key")
    assert app_settings.DEFAULTS["custom_prompts"]["manga"] == ""
    assert app_settings.DEFAULTS["gemini_api_keys"] == []


def test_keys_nobody_reads_any_more_are_dropped() -> None:
    assert "windows_voice" not in load({"windows_voice": "Hazel"})


def test_the_one_key_of_the_first_version_still_works() -> None:
    settings = load({"api_key": "sk-old", "model": "claude-opus-4-8"})
    assert settings["anthropic_api_keys"] == ["sk-old"]
    assert settings["anthropic_model"] == "claude-opus-4-8"
    assert settings["provider"] == "anthropic"


def test_one_key_per_service_becomes_a_list() -> None:
    settings = load({"gemini_api_key": "AIza-old", "openai_api_key": ""})
    assert settings["gemini_api_keys"] == ["AIza-old"]
    assert settings["openai_api_keys"] == []


def test_the_old_reading_direction_becomes_a_comic_type() -> None:
    assert load({"reading_direction": "ltr"})["comic_type"] == "western"
    assert load({"reading_direction": "?"})["comic_type"] == "manga"


RETIRED = [
    (f"{name}_model", old, new)
    for name, service in catalog.SERVICES.items()
    for old, new in service.models.retired.items()
] + [("tts_model", old, new) for old, new in catalog.SPEECH.retired.items()]


@pytest.mark.parametrize(("setting", "old", "new"), RETIRED)
def test_a_saved_model_that_is_gone_is_replaced(setting: str, old: str, new: str) -> None:
    """Otherwise the next book stops with a message about a model nobody chose."""
    settings = load({setting: old, "gemini_api_keys": ["key"]})
    assert settings[setting] == new  # type: ignore[literal-required]
    assert settings["gemini_api_keys"] == ["key"]


def test_a_model_that_still_exists_is_kept_even_when_it_is_not_the_default() -> None:
    assert load({"anthropic_model": "claude-sonnet-5-5"})["anthropic_model"] == "claude-sonnet-5-5"
