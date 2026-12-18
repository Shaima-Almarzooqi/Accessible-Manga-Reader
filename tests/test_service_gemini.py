"""What is particular to Gemini: the cap on reasoning, its filters and its limits."""

from typing import Any

import pytest

from core.services.errors import ApiError
from core.services.gemini import read_limit
from tests.internet import Internet, answer, client, refusal, reply

SCRIPT = "=== PAGE 1 ===\nA door."


def ask(model: str = "gemini-3.6-flash", keys: int = 1) -> str:
    return client("gemini", model, keys).request_scripts("Be exact.", [])


def allowance(internet: Internet, request: int = -1) -> Any:
    return internet.asked[request][2]["generationConfig"]


def test_reasoning_is_capped_and_paid_on_top_of_the_allowance_for_the_script(
    internet: Internet,
) -> None:
    internet.answers = [answer("gemini", SCRIPT)]
    ask()
    sent = allowance(internet)
    cap = sent["thinkingConfig"]["thinkingBudget"]
    # Twice the cap, since one model spent four times what it was given.
    assert sent["maxOutputTokens"] >= 8000 + 2 * cap


@pytest.mark.parametrize("model", ["gemini-3.5-flash-lite", "Gemini-3.1-Flash-Lite"])
def test_a_model_that_does_not_reason_is_not_made_to(internet: Internet, model: str) -> None:
    internet.answers = [answer("gemini", SCRIPT)]
    ask(model)
    assert allowance(internet) == {"maxOutputTokens": 8000}


def test_a_model_that_refuses_the_cap_is_asked_without_it_from_then_on(internet: Internet) -> None:
    internet.answers = [refusal(400, "Thinking budget is not supported."), answer("gemini", SCRIPT)]
    reader = client("gemini", "gemini-3.6-flash")
    assert reader.request_scripts("Be exact.", []) == SCRIPT
    reader.request_scripts("Be exact.", [])
    assert internet.waits == [0, 0, 0]
    assert "thinkingConfig" in allowance(internet, 0)
    assert allowance(internet, 1) == allowance(internet, 2) == {"maxOutputTokens": 8000}


@pytest.mark.parametrize(
    ("body", "says"),
    [
        ({"promptFeedback": {"blockReason": "OTHER"}}, "blocked this batch of pages"),
        ({"candidates": [{"finishReason": "SAFETY"}]}, "safety filtering"),
    ],
)
def test_pages_its_filters_stop_are_not_sent_again(
    internet: Internet, body: dict[str, Any], says: str
) -> None:
    internet.answers = [reply(body=body)]
    with pytest.raises(ApiError, match=says):
        ask(keys=2)
    assert len(internet.asked) == 1


def limited(message: str = "Quota exceeded.", **violation: str) -> dict[str, Any]:
    return {"error": {"message": message, "details": [{"violations": [violation]}]}}


DAILY = limited(quotaId="GenerateRequestsPerDayPerProjectPerModel-FreeTier", quotaValue="20")
NO_ACCESS = limited("Quota exceeded, limit: 0, model: gemini-x")


def test_a_key_that_is_done_for_today_makes_way_for_the_next(internet: Internet) -> None:
    internet.answers = [reply(429, DAILY), answer("gemini", SCRIPT)]
    assert ask(keys=2) == SCRIPT
    internet.answers = [reply(429, DAILY)]
    with pytest.raises(ApiError, match=r"resets at midnight Pacific time.*Quota exceeded\."):
        ask()


def test_a_model_that_needs_a_paid_account_is_not_tried_with_every_key(internet: Internet) -> None:
    internet.answers = [reply(429, NO_ACCESS)]
    with pytest.raises(ApiError, match="not available on your API key") as caught:
        ask(keys=3)
    assert len(internet.asked) == 1
    assert "midnight" not in str(caught.value)


@pytest.mark.parametrize(
    ("body", "daily", "no_access"),
    [
        (DAILY, True, False),
        (limited(quotaId="GenerateRequestsPerMinutePerProject"), False, False),
        (limited("You have reached your daily limit."), True, False),
        (NO_ACCESS, False, True),
        (limited(description="limit: 0"), False, True),
        (limited(quotaValue="0"), False, True),
        (limited("limit: 0.5 per second"), False, False),
        (None, False, False),
        ({"error": {"details": ["not what we expect", {"violations": None}]}}, False, False),
    ],
)
def test_what_kind_of_limit_it_is(body: Any, daily: bool, no_access: bool) -> None:
    limit = read_limit(body)
    assert (limit.daily, limit.no_access) == (daily, no_access)


def test_the_details_of_a_limit() -> None:
    body = limited(quotaMetric="requests")
    body["error"]["details"].append({"retryDelay": "41.5s"})
    limit = read_limit(body)
    assert (limit.explanation, limit.wait, limit.quota) == ("Quota exceeded.", 41.5, "requests")


def test_a_limit_without_details() -> None:
    limit = read_limit({})
    assert (limit.explanation, limit.wait, limit.quota) == ("Rate limit exceeded.", None, None)
