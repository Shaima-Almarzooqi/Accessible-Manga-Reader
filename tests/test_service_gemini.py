"""What is particular to Gemini: how it thinks, its filters and its limits."""

from typing import Any

import pytest

from core.services import catalog
from core.services.client import THINKING_ROOM
from core.services.errors import ApiError
from core.services.gemini import read_limit
from tests.internet import Internet, answer, client, reply

SCRIPT = "=== PAGE 1 ===\nA door."


def ask(model: str = "gemini-3.6-flash", keys: int = 1) -> str:
    return client("gemini", model, keys).request_scripts("Be exact.", [])


def allowance(internet: Internet, request: int = -1) -> Any:
    return internet.asked[request][2]["generationConfig"]


@pytest.mark.parametrize("model", ["gemini-3.6-flash", "gemini-3.5-flash-lite"])
def test_a_model_may_think_as_much_as_it_wants(internet: Internet, model: str) -> None:
    """A cap of 1,024 tokens kept Gemini from looking twice at who speaks."""
    internet.answers = [answer("gemini", SCRIPT)]
    ask(model)
    assert allowance(internet) == {"maxOutputTokens": 8000 + THINKING_ROOM}


def test_a_model_that_was_tried_thinks_as_hard_as_is_good_for_it(internet: Internet) -> None:
    internet.answers = [answer("gemini", SCRIPT)]
    models = catalog.SERVICES["gemini"].models
    model, level = next(iter(models.thinking.items()))
    ask(model)
    assert allowance(internet)["thinkingConfig"] == {"thinkingLevel": level}


@pytest.mark.parametrize(
    ("model", "asked"),
    [("gemini-4-hydrogen", True), ("gemini-helium", True), ("gemini-3.6-flash", False)],
)
def test_pages_are_not_kept_for_a_next_time(internet: Internet, model: str, asked: bool) -> None:
    """From 12 January 2027 Google asks a quarter more for what it keeps, and no page goes twice."""
    internet.answers = [answer("gemini", SCRIPT)]
    ask(model)
    assert (internet.asked[0][2].get("cacheControl") == {"mode": "OFF"}) is asked


def test_what_it_thinks_is_no_part_of_the_story(internet: Internet) -> None:
    parts = [{"text": "Who holds the gun?", "thought": True}, {"text": SCRIPT}]
    candidate = {"finishReason": "STOP", "content": {"parts": parts}}
    internet.answers = [reply(body={"candidates": [candidate]})]
    assert ask() == SCRIPT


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
