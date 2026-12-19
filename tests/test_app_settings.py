import json
from pathlib import Path
from typing import Any

import pytest

from core import app_settings, key_store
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
    assert settings["anthropic_model"] == "claude-opus-5-5"  # what came after the one it had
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


def in_file() -> str:
    return app_settings.path().read_text(encoding="utf-8")


def test_keys_are_kept_by_windows_and_not_in_the_file(windows_keys: dict[str, str]) -> None:
    settings = app_settings.load()
    settings["gemini_api_keys"] = ["first-key", "second-key"]
    app_settings.save(settings)
    assert "first-key" not in in_file()
    assert sorted(windows_keys.values()) == ["first-key", "second-key"]
    assert app_settings.load() == settings


def test_keys_an_earlier_version_left_in_the_file_move_out_at_the_start(
    windows_keys: dict[str, str],
) -> None:
    settings = load({"gemini_api_keys": ["old-key"], "verbosity": "concise"})
    assert settings["gemini_api_keys"] == ["old-key"]
    assert "old-key" not in in_file()
    assert list(windows_keys.values()) == ["old-key"]
    assert app_settings.load() == settings


def test_a_key_that_is_removed_is_gone(windows_keys: dict[str, str]) -> None:
    settings = load({"openai_api_keys": ["one", "two", "three"]})
    settings["openai_api_keys"] = ["three"]
    app_settings.save(settings)
    assert app_settings.load()["openai_api_keys"] == ["three"]
    assert list(windows_keys.values()) == ["three"]


def test_keys_windows_will_not_keep_stay_in_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_anything: str) -> None:
        raise key_store.KeyStoreError("not allowed here")

    monkeypatch.setattr(key_store, "_write", refuse)
    monkeypatch.setattr(key_store, "_read", refuse)
    settings = load({"gemini_api_keys": ["my-key"]})
    app_settings.save(settings)
    assert app_settings.load()["gemini_api_keys"] == ["my-key"]


def test_keys_in_the_file_are_newer_than_the_ones_windows_has(
    windows_keys: dict[str, str],
) -> None:
    """After a while with an older version, which only knows the file."""
    load({"gemini_api_keys": ["before"]})
    assert load({"gemini_api_keys": ["since"]})["gemini_api_keys"] == ["since"]
    assert list(windows_keys.values()) == ["since"]


def test_saving_something_else_does_not_write_the_keys_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load({"gemini_api_keys": ["key"]})
    written: list[str] = []
    monkeypatch.setattr(key_store, "_write", lambda entry, _service, _key: written.append(entry))
    settings["show_panel_labels"] = False
    app_settings.save(settings)
    assert written == []
