"""Setting up a service: what is missing, which models there are, and whether the keys work."""

import base64
from pathlib import Path
from typing import Any

import pytest
import requests
from PIL import Image

from core import app_settings
from core.services import catalog, connect
from core.services.client import Patience
from core.services.content import build_content, read_image
from core.services.errors import ApiError, http_hint
from tests.internet import TOGETHER, Internet, answer, refusal, reply

CLAUDE = {
    **app_settings.DEFAULTS,
    "provider": "anthropic",
    "anthropic_api_keys": ["key"],
    "anthropic_model": "claude-x",
}


@pytest.mark.parametrize(
    ("changes", "says"),
    [
        ({"anthropic_api_keys": []}, r"No Claude API key is set.*variable ANTHROPIC_API_KEY"),
        ({"provider": "gemini"}, r"free key at aistudio\.google\.com.*variable GEMINI_API_KEY"),
        ({"anthropic_model": ""}, "No model is set"),
        (
            {"provider": "custom", "custom_api_keys": ["key"], "custom_model": "x"},
            "needs an endpoint URL",
        ),
    ],
)
def test_what_is_missing_is_said_before_anything_is_sent(
    changes: dict[str, Any], says: str
) -> None:
    with pytest.raises(ApiError, match=says):
        connect.create_client(CLAUDE | changes)


def test_every_key_gets_a_client_of_its_own_with_the_readers_settings() -> None:
    reader = connect.create_client(CLAUDE | {"anthropic_api_keys": ["a", "b"], "max_tokens": 9000})
    assert [client.key for client in reader.clients] == ["a", "b"]
    assert {(client.model, client.max_tokens) for client in reader.clients} == {("claude-x", 9000)}


def names(*models: str) -> requests.Response:
    """The same list in the words of every protocol."""
    return reply(
        body={
            "data": [{"id": name} for name in models],
            "models": [
                {"name": f"models/{name}", "supportedGenerationMethods": ["generateContent"]}
                for name in models
            ],
        }
    )


@pytest.mark.parametrize(
    ("service", "listed", "kept"),
    [
        (
            "gemini",
            ["gemini-3.9-flash", "gemini-3.10-flash", "gemini-3.8-flash-tts", "imagen-5"],
            ["gemini-3.10-flash", "gemini-3.9-flash"],
        ),
        (
            "openai",
            ["gpt-5.9", "gpt-5.10", "gpt-image-2", "whisper-1", "o4-mini"],
            ["o4-mini", "gpt-5.10", "gpt-5.9"],
        ),
        (
            "anthropic",
            ["claude-opus-5-5", "claude-opus-5-6"],
            ["claude-opus-5-6", "claude-opus-5-5"],
        ),
        ("openrouter", ["z/y", "b/c", "x/y:free"], ["x/y:free", "b/c", "z/y"]),
        ("custom", ["llama", "any-name"], ["any-name", "llama"]),
    ],
)
def test_the_models_a_reader_can_use_newest_or_free_first(
    internet: Internet, service: str, listed: list[str], kept: list[str]
) -> None:
    internet.answers = [names(*listed)]
    assert connect.fetch_models(service, "key", TOGETHER) == kept
    # The address is for a service of the reader's own.
    assert (TOGETHER in internet.asked[0][0]) is (service == "custom")


def test_gemini_models_that_only_make_embeddings_are_left_out(internet: Internet) -> None:
    entry = {"name": "models/gemini-x", "supportedGenerationMethods": ["embedContent"]}
    internet.answers = [reply(body={"models": [entry]})]
    with pytest.raises(ApiError, match="no usable models"):
        connect.fetch_models("gemini", "key")


def test_models_that_say_they_cannot_see_are_left_out(internet: Internet) -> None:
    """Together sends a bare list, in which many models draw or speak instead."""
    internet.answers = [
        reply(
            body=[
                {"id": "reader", "type": "chat"},
                {"id": "painter", "type": "image"},
                {"id": "voice", "type": "audio"},
                {"id": "blind", "architecture": {"input_modalities": ["text"]}},
                {"id": "seeing", "architecture": {"input_modalities": ["text", "image"]}},
                {"id": "blind too", "supports_image_input": False},
                {"id": "seeing too", "supports_image_input": True},
                {"id": "silent-about-it"},
            ]
        )
    ]
    assert connect.fetch_models("custom", "key", TOGETHER) == [
        "reader",
        "seeing",
        "seeing too",
        "silent-about-it",
    ]


def test_together_is_asked_only_for_what_can_be_used(internet: Internet) -> None:
    internet.answers = [names("a")]
    for address in (TOGETHER, "https://api.fireworks.ai/inference/v1"):
        connect.fetch_models("custom", "key", address)
    assert [url for url, _headers, _body in internet.asked] == [
        f"{TOGETHER}/models?serverless=true",
        "https://api.fireworks.ai/inference/v1/models",
    ]


@pytest.mark.parametrize(
    ("service", "model", "pace", "asks"),
    [
        ("anthropic", "claude-opus-5-5", "faster", {"speed": "fast"}),
        ("anthropic", "claude-sonnet-5-5", "faster", {}),  # refuses a request that says so
        ("anthropic", "claude-opus-5-5", "cheaper", {}),
        ("openai", "gpt-6.1-terra", "faster", {"service_tier": "fast"}),
        ("gemini", "gemini-4-hydrogen", "faster", {"service_tier": "priority"}),
        ("gemini", "gemini-4-hydrogen", "cheaper", {"service_tier": "flex"}),
    ],
)
def test_another_pace_is_asked_where_it_can_be_had(
    internet: Internet, service: str, model: str, pace: str, asks: dict[str, str]
) -> None:
    internet.answers = [answer(catalog.SERVICES[service].protocol, "A door.")]
    settings = {**app_settings.DEFAULTS, "provider": service, f"{service}_model": model}
    for chosen in ("", pace):
        client = connect.create_client(
            {**settings, f"{service}_api_keys": ["key"], "pace": chosen}, None
        )
        client.request_scripts("Be exact.", [])
    usual, other = (body for _url, _headers, body in internet.asked)
    assert {name: other[name] for name in other if name not in usual} == asks


def test_the_cheaper_pace_waits_longer(internet: Internet) -> None:
    """Google refuses it whenever others want to go first."""
    internet.answers = [*[refusal(503)] * 7, answer("gemini", "A door.")]
    settings = {**app_settings.DEFAULTS, "gemini_api_keys": ["key"]}
    with pytest.raises(ApiError):
        connect.create_client(settings).request_scripts("Be exact.", [])
    internet.answers = [*[refusal(503)] * 7, answer("gemini", "A door.")]
    patient = connect.create_client({**settings, "pace": "cheaper"})
    assert patient.request_scripts("Be exact.", []) == "A door."


def test_somebody_who_waits_for_an_answer_gets_no_slow_one(internet: Internet) -> None:
    """Who asks about a page or tries a model, and not who has a whole book read."""
    internet.answers = [answer("gemini", "A door.")]
    settings = {**app_settings.DEFAULTS, "gemini_api_keys": ["key"], "pace": "cheaper"}
    connect.create_client(settings, Patience(attempts=2)).request_scripts("What is it?", [])
    assert "service_tier" not in internet.asked[0][2]


def test_a_model_that_has_a_newer_one_is_not_in_the_list(internet: Internet) -> None:
    """It would be replaced at once."""
    listed = [{"id": "claude-opus-5"}, {"id": "claude-opus-5-5"}]
    internet.answers = [reply(body={"data": listed})]
    assert connect.fetch_models("anthropic", "key") == ["claude-opus-5-5"]


@pytest.mark.parametrize(
    ("service", "told", "used"),
    [
        (
            "gemini",
            {
                "usageMetadata": {
                    "promptTokenCount": 900,
                    "candidatesTokenCount": 50,
                    "thoughtsTokenCount": 20,
                }
            },
            (900, 70),
        ),
        (
            "anthropic",
            {
                "usage": {
                    "input_tokens": 100,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 800,
                    "output_tokens": 70,
                }
            },
            (900, 70),
        ),
        ("openai", {"usage": {"prompt_tokens": 900, "completion_tokens": 70}}, (900, 70)),
        ("openai", {"usage": None}, (0, 0)),
        ("gemini", {}, (0, 0)),
    ],
)
def test_tokens_are_counted_as_the_service_tells_them(
    internet: Internet, service: str, told: dict[str, Any], used: tuple[int, int]
) -> None:
    """Also those of an answer that was cut off: they are paid for."""
    protocol = catalog.SERVICES[service].protocol
    internet.answers = [
        reply(body=answer(protocol, "A door.", cut_off).json() | told) for cut_off in (False, True)
    ]
    settings = {**app_settings.DEFAULTS, "provider": service, f"{service}_api_keys": ["key"]}
    client = connect.create_client(settings)
    client.request_scripts("Be exact.", [])
    with pytest.raises(ApiError):
        client.request_scripts("Be exact.", [])
    assert (client.used.read, client.used.written) == (2 * used[0], 2 * used[1])


@pytest.mark.parametrize(
    ("given", "says"),
    [
        (requests.ConnectionError("gone"), "Could not reach the service: gone"),
        (refusal(401), "The service rejected the API key."),
        (refusal(500), "The service returned HTTP 500: Their own words."),
        (reply(body="<html>"), "unreadable model list"),
    ],
)
def test_why_there_is_no_list(internet: Internet, given: Any, says: str) -> None:
    internet.answers = [given]
    with pytest.raises(ApiError, match=says):
        connect.fetch_models("anthropic", "key")


@pytest.mark.parametrize(
    ("key", "says"), [("", "Enter the API key"), ("key", "Enter the endpoint")]
)
def test_a_list_needs_a_key_and_an_address(key: str, says: str) -> None:
    with pytest.raises(ApiError, match=says):
        connect.fetch_models("custom", key, " ")


def test_each_key_is_tried_and_named_by_its_place_only(internet: Internet) -> None:
    internet.answers = [names("claude-x", "claude-y"), refusal(401), names("claude-x")]
    results = connect.check_keys("anthropic", ["secret-1", "secret-2", "secret-3"])
    text = connect.describe_key_check(results)
    assert "2 of 3 keys accepted" in text
    assert "Key 1: accepted. 2 models" in text
    assert "Key 2: not accepted. The service rejected the API key." in text
    assert "secret" not in text + repr(results)


def test_no_keys_to_try_says_so() -> None:
    assert connect.describe_key_check([]) == "No API keys are saved for this service."


def test_reference_pictures_come_first_and_are_fenced_off(tmp_path: Path) -> None:
    page = str(tmp_path / "7.jpg")
    Image.new("RGB", (6, 9)).save(page)
    content = build_content(
        [7], [page], "Read.", [("ann.png", "Ann", "red hair"), ("bob.png", "Bob", "")]
    )
    parts = [block.get("text") or block["path"] for block in content]
    assert "next 2 images" in parts[0]
    assert parts[1:5] == ["This is Ann (red hair):", "ann.png", "This is Bob:", "bob.png"]
    assert parts[5].startswith("END OF REFERENCE PICTURES")
    assert parts[6:] == ["Page 7:", page, "Read."]


def test_a_page_without_its_picture_is_a_mistake_of_ours() -> None:
    with pytest.raises(ValueError, match="shorter"):
        build_content([1], [], "Read.")


def test_only_a_status_we_know_gets_advice() -> None:
    known = (400, 401, 403, 404, 413, 422, 429, 500, 502, 503, 504, 529)
    assert all(http_hint(status) for status in known)
    assert http_hint(418) == ""


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "GIF", "WEBP"])
def test_a_picture_is_sent_as_what_it_is(tmp_path: Path, kind: str) -> None:
    """Whatever it is called: Claude refuses a whole request for one that is not what it says."""
    picture = tmp_path / "from the reader.jpg"
    Image.new("RGB", (4, 4)).save(picture, kind)
    said, data = read_image({"type": "image", "path": str(picture)})
    assert said == f"image/{kind.lower()}"
    assert base64.b64decode(data) == picture.read_bytes()
