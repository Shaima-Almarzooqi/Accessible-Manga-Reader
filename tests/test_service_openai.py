"""What is particular to OpenAI and the services that copied its protocol."""

import pytest

from core.services.errors import ApiError
from tests.internet import Internet, answer, client, refusal, reply

TOO_MUCH = "Request too large: Limit 30,000, Requested 45,120."


def failure(service: str, keys: int = 1) -> ApiError:
    with pytest.raises(ApiError) as caught:
        client(service, keys=keys).request_scripts("Be exact.", [])
    return caught.value


@pytest.mark.parametrize(
    ("model", "thinking", "room"),
    [("zai-org/GLM-5.3-Flash", "high", 32_000), ("some-model", None, 8_000)],
)
def test_a_model_thinks_as_hard_as_is_good_for_it(
    internet: Internet, model: str, thinking: str | None, room: int
) -> None:
    """Left to itself, some think until their tokens are gone and write nothing."""
    internet.answers = [answer("openai", "A door.")]
    client("custom", model=model).request_scripts("Be exact.", [])
    asked = internet.asked[0][2]
    assert asked.get("reasoning_effort") == thinking
    assert asked["max_completion_tokens"] == room


@pytest.mark.parametrize("thought", ["", "<think>Who holds the gun? Perhaps"])
def test_a_model_that_thinks_until_it_cannot_write_gets_more_room(
    internet: Internet, thought: str
) -> None:
    internet.answers = [answer("openai", thought, cut_off=True), answer("openai", "A door.")]
    asking = client("custom")
    for _page in range(2):
        assert asking.request_scripts("Be exact.", []) == "A door."
    given = [body["max_completion_tokens"] for _url, _headers, body in internet.asked]
    assert given == [8_000, 32_000, 32_000]


@pytest.mark.parametrize(("model", "times"), [("some-model", 2), ("zai-org/GLM-5.3-Flash", 1)])
def test_a_model_that_never_gets_to_writing_is_given_up(
    internet: Internet, model: str, times: int
) -> None:
    internet.answers = [answer("openai", "", cut_off=True)]
    with pytest.raises(ApiError, match="token"):
        client("custom", model=model).request_scripts("Be exact.", [])
    assert len(internet.asked) == times


@pytest.mark.parametrize("start", ["<think>Who holds the gun?", "Who holds the gun?"])
def test_what_a_model_thinks_is_no_part_of_the_story(internet: Internet, start: str) -> None:
    """Some servers send it along in the answer, with or without the sign it begins with."""
    internet.answers = [answer("openai", f"{start}\n=== PAGE 1 ===\nA draft.</think>\nA door.")]
    assert client("custom").request_scripts("Be exact.", []).strip() == "A door."


def test_an_account_without_credit_is_told_where_to_buy_it(internet: Internet) -> None:
    internet.answers = [refusal(429, "You exceeded your quota.", code="insufficient_quota")]
    error = failure("openai")
    assert "no API credit" in str(error)
    assert "ChatGPT Plus subscription does NOT include" in str(error)
    assert error.key_exhausted
    assert len(internet.asked) == 1


def test_another_service_without_credit_is_not_given_openais_advice(internet: Internet) -> None:
    internet.answers = [refusal(429, "Out of funds.", type="insufficient_quota")]
    error = str(failure("custom"))
    assert "Your Together account has no API credit" in error
    assert "Together's explanation: Out of funds." in error
    assert "ChatGPT" not in error
    assert "openai" not in error.lower()


def test_a_request_over_the_limit_of_a_whole_minute_is_not_repeated(internet: Internet) -> None:
    internet.answers = [refusal(429, TOO_MUCH)]
    error = failure("openai", keys=2)
    assert "Lower Pages per request" in str(error)
    assert "some-model" in str(error)
    assert len(internet.asked) == 1


def test_a_limit_with_room_for_this_request_is_waited_out(internet: Internet) -> None:
    internet.answers = [
        refusal(429, "Limit 30,000, Used 29,000, Requested 4,120."),
        answer("openai", "A door."),
    ]
    assert client("openai").request_scripts("Be exact.", []) == "A door."
    assert internet.waits == [0, 10]


@pytest.mark.parametrize("message", ["tokens per day (TPD)", "Limit reached (RPD)", "50 per day"])
def test_a_daily_limit_is_not_waited_out(internet: Internet, message: str) -> None:
    internet.answers = [refusal(429, message)]
    error = failure("openai")
    assert str(error).startswith("OpenAI's daily limit for model some-model")
    assert error.key_exhausted
    assert len(internet.asked) == 1


@pytest.mark.parametrize("body", ["not JSON", {}, ["a list"], {"error": "just a string"}])
def test_a_limit_without_an_explanation_gets_one(internet: Internet, body: object) -> None:
    internet.answers = [reply(429, body)]
    assert "rate limit: Rate limit exceeded." in str(failure("openrouter"))


def test_pages_its_filter_stops_are_not_sent_again(internet: Internet) -> None:
    internet.answers = [reply(body={"choices": [{"finish_reason": "content_filter"}]})]
    assert str(failure("custom")).startswith("Together's content filter stopped this batch")
    assert len(internet.asked) == 1


@pytest.mark.parametrize(
    ("service", "url"),
    [
        ("openai", "https://api.openai.com/v1/chat/completions"),
        ("openrouter", "https://openrouter.ai/api/v1/chat/completions"),
        ("custom", "https://api.together.xyz/v1/chat/completions"),
    ],
)
def test_a_request_goes_to_the_service_that_was_chosen(
    internet: Internet, service: str, url: str
) -> None:
    internet.answers = [answer("openai", "A door.")]
    client(service).request_scripts("Be exact.", [])
    asked, headers, _ = internet.asked[0]
    assert asked == url
    assert headers == {"Authorization": "Bearer key-1"}


@pytest.mark.parametrize(
    ("service", "model", "told"),
    [
        ("openai", "gpt-6.1-terra", True),
        ("openai", "gpt-5.4-mini", False),
        ("openrouter", "gpt-6.1-terra", False),
        ("custom", "gpt-6.1-terra", False),
    ],
)
def test_only_the_instructions_are_kept_where_keeping_costs_more(
    internet: Internet, service: str, model: str, told: bool
) -> None:
    """An older model, or a service that only speaks the same language, can refuse the word."""
    internet.answers = [answer("openai", "A door.")]
    client(service, model=model).request_scripts("Be exact.", [{"type": "text", "text": "Page 1:"}])
    asked = internet.asked[0][2]
    assert ("prompt_cache_options" in asked) is told
    assert ("prompt_cache_breakpoint" in str(asked["messages"][0])) is told
    assert "prompt_cache" not in str(asked["messages"][1])
    assert "Be exact." in str(asked["messages"][0])
