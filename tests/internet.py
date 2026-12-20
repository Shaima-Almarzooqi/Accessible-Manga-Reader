"""Stands in for the internet, so a test can go through a whole service client."""

import json
from typing import Any

import requests

from core import app_settings
from core.services import connect
from core.services.rotation import RotatingClient

TOGETHER = "https://api.together.xyz/v1"


def reply(status: int = 200, body: Any = None, **headers: str) -> requests.Response:
    """An answer with JSON, or with bare text when body is a string."""
    response = requests.Response()
    response.status_code = status
    response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
    response.headers.update({name.replace("_", "-"): value for name, value in headers.items()})
    return response


def refusal(status: int, message: str = "Their own words.", **error: Any) -> requests.Response:
    return reply(status, {"error": {"message": message, **error}})


def answer(protocol: str, text: str, cut_off: bool = False) -> requests.Response:
    """A model's answer, the way each protocol wraps it."""
    if protocol == "gemini":
        candidate = {
            "finishReason": "MAX_TOKENS" if cut_off else "STOP",
            "content": {"parts": [{"text": text}] if text else []},
        }
        return reply(body={"candidates": [candidate]})
    if protocol == "anthropic":
        stop = "max_tokens" if cut_off else "end_turn"
        return reply(body={"stop_reason": stop, "content": [{"type": "text", "text": text}]})
    choice = {"finish_reason": "length" if cut_off else "stop", "message": {"content": text}}
    return reply(body={"choices": [choice]})


class Internet:
    """Gives its answers in order, the last one for ever.

    asked holds the address, headers and body of every request, waits the seconds
    that went by before each.
    """

    def __init__(self) -> None:
        self.answers: list[requests.Response | Exception] = []
        self.asked: list[tuple[str, dict[str, str], Any]] = []
        self.waits: list[float] = []
        self.waited = 0.0

    def post(self, url: str, headers: dict[str, str], json: Any, timeout: float) -> Any:
        # As it was when it was sent: a client may change it for the next time.
        self.asked.append((url, headers, dict(json)))
        self.waits.append(self.waited)
        self.waited = 0.0
        given = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(given, Exception):
            raise given
        return given

    def get(self, url: str, headers: dict[str, str], timeout: float) -> Any:
        return self.post(url, headers, {}, timeout)

    def sleep(self, seconds: float) -> None:
        self.waited += seconds


def client(service: str, model: str = "some-model", keys: int = 1) -> RotatingClient:
    return connect.create_client(
        {
            **app_settings.DEFAULTS,
            "provider": service,
            f"{service}_api_keys": [f"key-{number}" for number in range(1, keys + 1)],
            f"{service}_model": model,
            "custom_base_url": TOGETHER,
        }
    )
