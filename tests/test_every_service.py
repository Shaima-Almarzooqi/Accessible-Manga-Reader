"""What holds for every service alike: waiting, asking again, and saying what went wrong.

Each test goes through the whole client, with only the internet replaced.
"""

from collections.abc import Callable

import pytest
import requests

from core.services.errors import ApiError, CancelledError
from tests.internet import Internet, answer, client, refusal, reply

# The service, what messages call it, and the protocol it speaks.
SERVICES = [
    ("gemini", "Gemini", "gemini"),
    ("anthropic", "Claude", "anthropic"),
    ("openai", "OpenAI", "openai"),
    ("openrouter", "OpenRouter", "openai"),
    ("custom", "Together", "openai"),
]
SCRIPT = "=== PAGE 1 ===\nPanel 1 (center): A door."


def ask(service: str, cancel_check: Callable[[], bool] | None = None) -> str:
    return client(service).request_scripts("Be exact.", [], cancel_check)


def failure(service: str) -> ApiError:
    with pytest.raises(ApiError) as caught:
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
    assert internet.waited == 0  # not once more for nothing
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
def test_a_key_without_credit_makes_way_for_another(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [refusal(402, "Your prepayment credits are depleted.")]
    error = failure(service)
    assert str(error).startswith(f"Your {name} account has no API credit")
    assert error.key_exhausted


@every_service
def test_a_model_that_spends_everything_on_thinking_is_given_up(
    internet: Internet, service: str, name: str, protocol: str
) -> None:
    internet.answers = [answer(protocol, "", cut_off=True)]
    assert "before writing any of the script" in str(failure(service))
    # At OpenAI's protocol once more, with room to think: see test_service_openai.py.
    assert len(internet.asked) == (2 if protocol == "openai" else 1)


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
    with pytest.raises(CancelledError):
        ask(service, cancel_check=lambda: next(looks))
    assert internet.waited == 2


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


def test_when_every_key_is_limited_the_first_sits_it_out(internet: Internet) -> None:
    internet.answers = [refusal(429)]
    rotating = client("anthropic", keys=2)
    switches: list[int] = []
    rotating.on_key_switch = lambda key, _total, _reason: switches.append(key)
    with pytest.raises(ApiError, match=r"All 2 API keys.*key 1: .*key 2: .*key 1: ") as caught:
        rotating.request_scripts("Be exact.", [])
    assert "separate projects" in str(caught.value)
    assert internet.waits == [0, 0, 0, 10, 20, 40, 80]
    assert switches == [2]
