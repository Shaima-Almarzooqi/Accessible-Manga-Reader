"""What holds for every service alike: waiting, asking again, and saying what went wrong.

Each test goes through the whole client, with only the internet replaced.
"""

import json
import time
from collections.abc import Callable
from typing import Any

import pytest
import requests

from core import api_client, app_settings

TOGETHER = "https://api.together.xyz/v1"
# The service, what messages call it, and the protocol it speaks.
SERVICES = [
    ("gemini", "Gemini", "gemini"),
    ("anthropic", "Claude", "anthropic"),
    ("openai", "OpenAI", "openai"),
    ("openrouter", "OpenRouter", "openai"),
    ("custom", "Together", "openai"),
]
SCRIPT = "=== PAGE 1 ===\nPanel 1 (center): A door."


def reply(status: int = 200, body: Any = None, **headers: str) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = body.encode() if isinstance(body, str) else json.dumps(body).encode()
    response.headers.update({name.replace("_", "-"): value for name, value in headers.items()})
    return response


def refusal(status: int, message: str = "Their own words.", **headers: str) -> requests.Response:
    return reply(status, {"error": {"message": message}}, **headers)


def answer(protocol: str, text: str, cut_off: bool = False) -> requests.Response:
    """A model's answer, the way each protocol wraps it."""
    if protocol == "gemini":
        finish = "MAX_TOKENS" if cut_off else "STOP"
        parts = [{"text": text}] if text else []
        return reply(body={"candidates": [{"finishReason": finish, "content": {"parts": parts}}]})
    if protocol == "anthropic":
        stop = "max_tokens" if cut_off else "end_turn"
        return reply(body={"stop_reason": stop, "content": [{"type": "text", "text": text}]})
    finish = "length" if cut_off else "stop"
    return reply(body={"choices": [{"finish_reason": finish, "message": {"content": text}}]})


class Internet:
    """Gives its answers in order, and keeps what was asked and the seconds waited before it."""

    def __init__(self) -> None:
        self.answers: list[requests.Response | Exception] = []
        self.asked: list[tuple[str, dict[str, str], Any]] = []
        self.waits: list[float] = []
        self._waited = 0.0

    def post(self, url: str, headers: dict[str, str], json: Any, timeout: float) -> Any:
        self.asked.append((url, headers, json))
        self.waits.append(self._waited)
        self._waited = 0.0
        given = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(given, Exception):
            raise given
        return given

    def sleep(self, seconds: float) -> None:
        self._waited += seconds


@pytest.fixture
def internet(monkeypatch: pytest.MonkeyPatch) -> Internet:
    replaced = Internet()
    monkeypatch.setattr(requests, "post", replaced.post)
    monkeypatch.setattr(time, "sleep", replaced.sleep)
    return replaced


def client(service: str, keys: int = 1) -> Any:
    return api_client.create_client(
        {
            **app_settings.DEFAULTS,
            "provider": service,
            f"{service}_api_keys": [f"key-{number}" for number in range(1, keys + 1)],
            f"{service}_model": "some-model",
            "custom_base_url": TOGETHER,
        }
    )


def ask(service: str, cancel_check: Callable[[], bool] | None = None) -> str:
    return str(client(service).request_scripts("Be exact.", [], cancel_check=cancel_check))


def failure(service: str) -> api_client.ApiError:
    with pytest.raises(api_client.ApiError) as caught:
        ask(service)
    return caught.value


every_service = pytest.mark.parametrize(("service", "name", "protocol"), SERVICES)


@every_service
def test_a_good_answer_is_passed_on(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [answer(protocol, SCRIPT)]
    assert ask(service) == SCRIPT


@every_service
@pytest.mark.parametrize("status", [500, 502, 503, 504, 529])
def test_a_service_in_trouble_is_asked_again(
    internet: Internet, service: str, name: str, protocol: str, status: int
) -> None:
    internet.answers = [refusal(status), refusal(status), answer(protocol, SCRIPT)]
    assert ask(service) == SCRIPT
    assert internet.waits == [0, 10, 20]


@every_service
def test_a_lost_connection_is_tried_again(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [requests.ConnectionError("gone"), answer(protocol, SCRIPT)]
    assert ask(service) == SCRIPT
    assert internet.waits == [0, 10]


@every_service
def test_an_answer_with_nothing_in_it_is_asked_for_again(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [answer(protocol, " "), reply(body={}), answer(protocol, SCRIPT)]
    assert ask(service) == SCRIPT


@every_service
def test_after_five_times_it_gives_up_and_says_why(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [answer(protocol, "")]
    error = failure(service)
    assert internet.waits == [0, 10, 20, 40, 80]
    assert "after 5 attempts" in str(error)
    assert f"{name} returned an empty response" in str(error)
    assert "Your progress is saved" in str(error)


@every_service
def test_a_limit_is_waited_out_as_long_as_the_service_asks_within_reason(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    def limited(seconds: int) -> requests.Response:
        body = {"error": {"message": "Slow down.", "details": [{"retryDelay": f"{seconds}s"}]}}
        return reply(429, body, Retry_After=str(seconds))

    internet.answers = [limited(3), limited(45), limited(900), answer(protocol, SCRIPT)]
    assert ask(service) == SCRIPT
    assert internet.waits == [0, 10, 45, 120]


@every_service
def test_a_script_that_was_cut_off_is_never_taken_for_a_whole_one(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [answer(protocol, SCRIPT, cut_off=True)]
    error = str(failure(service))
    assert error.startswith(f"{name} ran out of its token allowance partway")
    assert "Lower Pages per request" in error
    assert len(internet.asked) == 1  # asking again would stop at the same place


@every_service
def test_a_model_that_spent_everything_on_thinking_is_not_asked_again(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [answer(protocol, "", cut_off=True)]
    assert "before writing any of the script" in str(failure(service))
    assert len(internet.asked) == 1


@every_service
@pytest.mark.parametrize(
    ("status", "says", "another_key_may_help"),
    [
        (400, "rejected the request: Their own words.", False),
        (401, "rejected the API key", True),
        (403, "rejected the API key", True),
        (404, "does not have a model called 'some-model'", False),
        (418, "request failed: HTTP 418. Their own words.", False),
    ],
)
def test_a_refusal_is_final_and_says_who_and_why(
    internet: Internet,
    service: str,
    name: str,
    protocol: str,
    status: int,
    says: str,
    another_key_may_help: bool,
) -> None:
    internet.answers = [refusal(status)]
    error = failure(service)
    assert str(error).startswith(f"{name} {says}")
    assert error.key_exhausted is another_key_may_help
    assert len(internet.asked) == 1


@every_service
def test_an_answer_that_is_no_answer_is_final(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [reply(body="<html>")]
    assert str(failure(service)) == f"{name} returned an unreadable response."


@every_service
def test_the_reader_can_stop_the_waiting(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [refusal(503)]
    looks = iter([False, False, False, True])
    with pytest.raises(api_client.ApiError, match="Cancelled"):
        ask(service, cancel_check=lambda: next(looks))
    assert internet._waited == 2


@every_service
def test_a_limited_key_makes_way_for_the_next_without_waiting(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [refusal(429), refusal(429), answer(protocol, SCRIPT)]
    rotating = client(service, keys=3)
    switches: list[tuple[int, int, str]] = []
    rotating.on_key_switch = lambda *switch: switches.append(switch)
    assert rotating.request_scripts("Be exact.", []) == SCRIPT
    assert internet.waits == [0, 0, 0]
    assert [(key, total) for key, total, _ in switches] == [(2, 3), (3, 3)]
    assert switches[0][2].startswith(f"{name} is limiting how often this key may be used")
