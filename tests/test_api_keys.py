import pytest

from core import api_client
from core.services import api_keys, catalog

TOGETHER = "https://api.together.xyz/v1"


def test_a_key_in_the_environment_is_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", " from-environment ")
    assert api_keys.for_service({"anthropic_api_keys": []}, "anthropic") == ["from-environment"]


def test_keys_saved_in_settings_go_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """Somebody saved them for this app; the variable may be meant for, and billed to, another."""
    monkeypatch.setenv("GEMINI_API_KEY", "from-environment")
    settings = {"gemini_api_keys": ["one", "two"]}
    assert api_keys.for_service(settings, "gemini") == ["one", "two"]


def test_blank_lines_are_not_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "from-environment")
    assert api_keys.for_service({"gemini_api_keys": ["", "  "]}, "gemini") == ["from-environment"]


def test_without_any_key_there_is_nothing_to_try() -> None:
    assert api_keys.for_service({}, "openai") == []


@pytest.mark.parametrize(
    ("address", "name"),
    [
        (TOGETHER, "TOGETHER_API_KEY"),
        ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
        ("https://api.together.xyz.example.com/v1", "CUSTOM_API_KEY"),
        ("https://models.example.com/v1", "CUSTOM_API_KEY"),
        ("", "CUSTOM_API_KEY"),
    ],
)
def test_a_service_of_your_own_uses_the_variable_of_its_address(address: str, name: str) -> None:
    assert catalog.key_variable("custom", address) == name


def test_a_model_on_this_computer_needs_no_key() -> None:
    settings = {"custom_base_url": "http://localhost:11434/v1"}
    assert api_keys.for_service(settings, "custom") == ["local"]


def test_the_client_uses_the_key_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOGETHER_API_KEY", "from-environment")
    settings = {"provider": "custom", "custom_base_url": TOGETHER, "custom_model": "some-model"}
    client = api_client.create_client(settings)
    assert client.api_keys == ["from-environment"]


def test_a_missing_key_says_which_variable_would_do() -> None:
    with pytest.raises(api_client.ApiError, match="ANTHROPIC_API_KEY"):
        api_client.create_client({"provider": "anthropic"})
