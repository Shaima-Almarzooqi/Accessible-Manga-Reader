"""Rules every entry in data/services.toml and data/models.toml has to keep.

A model is added, moved or retired in the file alone; these hold whatever is in it.
"""

import pytest

from core import app_settings, tts
from core.services import catalog, connect

SERVICES = list(catalog.SERVICES)
MODELS = {name: service.models for name, service in catalog.SERVICES.items()}


@pytest.mark.parametrize("service", SERVICES)
def test_a_service_can_be_chosen_saved_and_used(service: str) -> None:
    assert f"{service}_api_keys" in app_settings.DEFAULTS
    assert f"{service}_model" in app_settings.DEFAULTS
    assert catalog.SERVICES[service].protocol in connect.PROTOCOLS


@pytest.mark.parametrize("service", SERVICES)
def test_the_suggestions_hold_together(service: str) -> None:
    models = MODELS[service]
    assert len(set(models.suggested)) == len(models.suggested)
    if models.suggested:
        assert models.default in models.suggested
    if models.recommended:
        # Settings would otherwise recommend one model and start with another.
        assert models.recommended == models.default


@pytest.mark.parametrize(
    ("offered", "retired"),
    [
        *((models.suggested, models.retired) for models in MODELS.values()),
        ([name for name, _label in tts.TTS_MODELS], catalog.SPEECH.retired),
    ],
)
def test_a_retired_model_is_gone_and_leads_to_one_that_is_offered(
    offered: list[str], retired: dict[str, str]
) -> None:
    assert not set(retired) & set(offered)
    assert set(retired.values()) <= set(offered)


@pytest.mark.parametrize(
    ("address", "name"),
    [
        ("https://api.together.xyz/v1", "Together"),
        ("http://localhost:11434/v1/", "Local Ollama"),
        ("http://localhost:8080/v1", "localhost:8080"),
    ],
)
def test_a_service_of_your_own_is_called_by_its_address(address: str, name: str) -> None:
    assert catalog.name("custom", address) == name


def test_the_voice_model_of_a_new_reader_is_one_that_is_offered() -> None:
    assert catalog.SPEECH.default == tts.DEFAULT_TTS_MODEL


def test_the_recommended_model_is_marked_and_the_mark_is_never_saved() -> None:
    for name, models in MODELS.items():
        for model in models.suggested:
            label = catalog.model_label(name, model)
            assert (label != model) is (model == models.recommended)
            assert catalog.model_from_label(label) == model


def test_a_model_typed_by_hand_is_taken_as_it_is() -> None:
    assert catalog.model_from_label("  my-own-model ") == "my-own-model"
    assert catalog.model_from_label("") == ""
    assert catalog.model_label("custom", "") == ""


@pytest.mark.parametrize(
    ("address", "local"),
    [
        ("http://localhost:11434/v1", True),
        ("http://127.0.0.1:1234/v1", True),
        ("HTTP://LocalHost:8080/v1", True),
        ("http://[::1]:5000/v1", True),
        ("https://openrouter.ai/api/v1", False),
        ("https://localhost.evil.com/v1", False),
        ("http://[broken", False),
        ("", False),
    ],
)
def test_only_this_computer_counts_as_local(address: str, local: bool) -> None:
    assert catalog.is_local(address) is local
