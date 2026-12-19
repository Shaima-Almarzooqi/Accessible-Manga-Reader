"""What the reader chose, kept in settings.json between runs. The API keys go to key_store.

A plain dictionary with typed keys: it goes to and from the file as it is, and a
misspelt key is an error for the type checker instead of a silent default.
"""

import copy
import json
from pathlib import Path
from typing import Any, TypedDict, cast

from . import config, diagnostics, key_store
from .services import catalog


class Settings(TypedDict):
    provider: str  # a service from data/services.toml
    gemini_api_keys: list[str]
    gemini_model: str
    anthropic_api_keys: list[str]
    anthropic_model: str
    openai_api_keys: list[str]
    openai_model: str
    openrouter_api_keys: list[str]
    openrouter_model: str
    custom_api_keys: list[str]
    custom_model: str
    custom_base_url: str

    pages_per_request: int
    max_tokens: int
    request_delay_seconds: float
    pace: str  # faster for more money, cheaper for later, or empty: as usual

    output_language: str
    verbosity: str  # concise, detailed, extensive
    script_style: str  # panel or story, for a book that has none of its own yet
    check_stories: bool  # lay a story beside all its pages once it is told
    comic_type: str  # manga, manhwa, webtoon, western
    custom_prompts: dict[str, str]  # extra instructions per comic type
    show_reading_options: bool  # ask before a book is read for the first time

    reader_view: str  # book, page, panel
    show_panel_labels: bool
    converted_pages_one_page: bool

    tts_engine: str
    tts_model: str
    tts_voice: str
    say_page_numbers: bool
    kokoro_language: str
    kokoro_voice_by_language: dict[str, str]

    check_updates_on_start: bool
    include_beta_updates: bool
    dismissed_update_version: str  # the version not to mention again
    detailed_log: bool


DEFAULTS: Settings = {
    "provider": "gemini",
    "gemini_api_keys": [],
    "gemini_model": catalog.SERVICES["gemini"].models.default,
    "anthropic_api_keys": [],
    "anthropic_model": catalog.SERVICES["anthropic"].models.default,
    "openai_api_keys": [],
    "openai_model": catalog.SERVICES["openai"].models.default,
    "openrouter_api_keys": [],
    "openrouter_model": catalog.SERVICES["openrouter"].models.default,
    "custom_api_keys": [],
    "custom_model": "",
    "custom_base_url": "",
    "pages_per_request": 4,
    "max_tokens": 8000,
    # Stays under the requests per minute Gemini allows without payment.
    "request_delay_seconds": 7.0,
    "pace": "",
    "output_language": "English",
    "verbosity": "detailed",
    "script_style": "panel",
    "check_stories": True,
    "comic_type": "manga",
    "custom_prompts": {"manga": "", "manhwa": "", "webtoon": "", "western": ""},
    "show_reading_options": True,
    "reader_view": "book",
    "show_panel_labels": True,
    "converted_pages_one_page": True,
    "tts_engine": "kokoro",
    "tts_model": catalog.SPEECH.default,
    "tts_voice": "Kore",
    "say_page_numbers": False,
    "kokoro_language": "en-us",
    "kokoro_voice_by_language": {},
    "check_updates_on_start": True,
    "include_beta_updates": True,
    "dismissed_update_version": "",
    "detailed_log": False,
}


def path() -> Path:
    return config.data_dir() / "settings.json"


def load() -> Settings:
    """The saved settings over the defaults. An unreadable file gives the defaults."""
    settings: dict[str, Any] = copy.deepcopy(dict(DEFAULTS))
    try:
        saved = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = None
    if isinstance(saved, dict):
        _migrate(saved)
        settings.update({key: saved[key] for key in DEFAULTS if key in saved})
    # Versions up to 1.1.0 kept the keys in the file. Those move out of it at once.
    keys_in_file = any(settings[_keys(service)] for service in catalog.SERVICES)
    for service in catalog.SERVICES:
        settings[_keys(service)] = settings[_keys(service)] or _stored_keys(service)
    if keys_in_file:
        save(cast(Settings, settings))
    return cast(Settings, settings)


def save(settings: Settings) -> None:
    """Write beside the file and swap, so a crash never leaves half a file."""
    content: dict[str, Any] = dict(settings)
    for service in catalog.SERVICES:
        try:
            key_store.save(service, content[_keys(service)])
            del content[_keys(service)]
        except key_store.KeyStoreError as error:
            # They stay in the file: readable there is better than lost.
            diagnostics.failure("settings", "Windows did not keep the keys", error)
    target = path()
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(target)


def _keys(service: str) -> str:
    return f"{service}_api_keys"


def _stored_keys(service: str) -> list[str]:
    try:
        return key_store.load(service)
    except key_store.KeyStoreError as error:
        diagnostics.failure("settings", "Windows did not give the keys", error)
        return []


def _migrate(saved: dict[str, Any]) -> None:
    """Bring settings written by an earlier version up to date, in place."""
    # One key and model, from before there was a choice of service.
    if "api_key" in saved and "anthropic_api_key" not in saved:
        saved["anthropic_api_key"] = saved.pop("api_key")
        if saved["anthropic_api_key"]:
            saved.setdefault("provider", "anthropic")
    if "model" in saved and "anthropic_model" not in saved:
        saved["anthropic_model"] = saved.pop("model")
    # One key per service, from before there could be several.
    for service in ("gemini", "anthropic", "openai"):
        single, several = f"{service}_api_key", f"{service}_api_keys"
        if single in saved and several not in saved:
            key = saved.pop(single)
            saved[several] = [key] if isinstance(key, str) and key else []
    if "reading_direction" in saved and "comic_type" not in saved:
        by_direction = {"rtl": "manga", "ltr": "western", "vertical": "webtoon"}
        saved["comic_type"] = by_direction.get(saved.pop("reading_direction"), "manga")
    # Models that no longer exist.
    current = {f"{name}_model": service.models for name, service in catalog.SERVICES.items()}
    for setting, models in {**current, "tts_model": catalog.SPEECH}.items():
        if saved.get(setting) in models.retired:
            saved[setting] = models.retired[saved[setting]]
