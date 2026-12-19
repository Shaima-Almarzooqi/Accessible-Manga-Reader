"""Rules every entry in data/services.toml and data/models.toml has to keep.

A model is added, moved or retired in the file alone; these hold whatever is in it.
"""

import pytest

from core import app_settings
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
    assert set(models.known_for.values()) <= set(catalog.KNOWN_FOR)
    start = [model for model, reason in models.known_for.items() if reason == "start"]
    # Settings would otherwise advise one model to begin with and begin with another.
    assert start in ([], [models.default])


@pytest.mark.parametrize("service", SERVICES)
def test_what_was_tried_is_told_in_words_a_service_knows(service: str) -> None:
    models = MODELS[service]
    assert bool(models.paced) is bool(catalog.SERVICES[service].paces)
    assert set(models.paced) <= set(models.suggested)
    assert set(catalog.SERVICES[service].paces) <= {"faster", "cheaper"}
    assert set(models.thinking.values()) <= {"minimal", "low", "medium", "high", "xhigh"}
    # A check sends every picture of a whole issue.
    checkers = {*models.editors, *models.panel_editors}
    assert all(catalog.takes_pictures(service, model) for model in checkers)


@pytest.mark.parametrize(
    ("offered", "retired"),
    [
        *((models.suggested, models.retired) for models in MODELS.values()),
        (catalog.SPEECH.suggested, catalog.SPEECH.retired),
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
    assert catalog.SPEECH.default in catalog.SPEECH.suggested


def test_what_a_model_is_known_for_is_shown_and_never_saved() -> None:
    for name, models in MODELS.items():
        offered = [*models.suggested, *models.known_for]
        for model in offered:
            label = catalog.model_label(name, model)
            assert (label != model) is (model in models.known_for)
            assert catalog.model_from_label(label) == model


def test_an_address_of_your_own_offers_the_models_that_were_tried_there() -> None:
    fireworks = "https://api.fireworks.ai/inference/v1"
    offered = catalog.suggested("custom", fireworks)
    assert offered
    assert set(offered) <= set(MODELS["custom"].pictures)
    assert catalog.suggested("custom", "https://example.org/v1") == []
    assert catalog.suggested("gemini") == MODELS["gemini"].suggested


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
