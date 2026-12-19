"""What is particular to Claude."""

import pytest

from core import app_settings
from core.services.errors import ApiError
from tests.internet import Internet, client, reply


def test_only_the_text_of_an_answer_is_the_script(internet: Internet) -> None:
    thinking = {"type": "thinking", "thinking": "Hm.", "text": "Hm."}
    blocks = [thinking, {"type": "text", "text": "A door"}, {"type": "text", "text": " opens."}]
    internet.answers = [reply(body={"stop_reason": "end_turn", "content": blocks})]
    assert client("anthropic").request_scripts("Be exact.", []) == "A door opens."


def test_pages_it_declines_are_not_sent_again(internet: Internet) -> None:
    internet.answers = [reply(body={"stop_reason": "refusal", "content": []})]
    with pytest.raises(ApiError, match="Claude declined to process this batch"):
        client("anthropic", keys=2).request_scripts("Be exact.", [])
    assert len(internet.asked) == 1


def test_reasoning_does_not_take_the_room_of_the_script(internet: Internet) -> None:
    internet.answers = [
        reply(body={"stop_reason": "end_turn", "content": [{"type": "text", "text": "A door."}]})
    ]
    client("anthropic").request_scripts("Be exact.", [])
    assert internet.asked[0][2]["max_tokens"] >= app_settings.DEFAULTS["max_tokens"] + 6000
