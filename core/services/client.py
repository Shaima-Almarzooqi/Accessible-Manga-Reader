"""Asking a service to read pages, whichever service it is.

ServiceClient holds what the services have in common: sending, waiting, asking
again, and saying what went wrong. A subclass per protocol only knows how a
request is written and how an answer is read.
"""

import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from core import diagnostics
from core.texts import tr

from .catalog import Models
from .content import Block
from .errors import (
    NO_CONNECTION,
    ApiError,
    CancelledError,
    RateLimitError,
    TryAgainError,
    http_hint,
    retry_after,
    service_message,
)

if TYPE_CHECKING:
    from requests import Response

CancelCheck = Callable[[], bool]

# Trouble on their side that tends to pass. 529 is Anthropic's code for overloaded.
_BUSY = (500, 502, 503, 504, 529)
# Each wait is twice as long as the one before, up to this many seconds.
_LONGEST_WAIT = 120.0

# In tokens. Thinking is paid from the same allowance as the script, so it gets this much on
# top. What is not used costs nothing.
THINKING_ROOM = 24_000
_LIST_TIMEOUT = 30


@dataclass(frozen=True)
class Patience:
    """How often to ask, how many seconds to wait before the second time, and how many for an
    answer."""

    attempts: int = 5
    first_wait: float = 10.0
    answer: float = 600.0


@dataclass(frozen=True)
class Usage:
    """What answers took, in tokens: read by the model, and written by it with what it thought."""

    read: int = 0
    written: int = 0

    def plus(self, other: "Usage") -> "Usage":
        return Usage(self.read + other.read, self.written + other.written)


class ServiceClient(ABC):
    """One key for one model of one service.

    name is what messages call the service, address the root of its API.
    """

    def __init__(
        self,
        name: str,
        address: str,
        key: str,
        model: str = "",
        max_tokens: int = 8000,
        patience: Patience | None = None,
        thinking: str = "",
        extra: Mapping[str, Any] | None = None,
    ) -> None:
        self.name = name
        self.address = address.strip().rstrip("/")
        self.key = key
        diagnostics.hide(key)  # a service can repeat it in what it answers
        self.model = model
        self.max_tokens = max_tokens
        self.patience = patience or Patience()
        self.thinking = thinking  # how hard to think; empty: what the model does by itself
        self.extra = extra or {}  # what every request says besides
        self.used = Usage()
        # Called with the seconds, before it waits to ask again.
        self.on_wait: Callable[[float], None] | None = None

    # What each protocol says for itself.

    @property
    @abstractmethod
    def url(self) -> str:
        """Where to send a request."""

    @property
    def models_url(self) -> str:
        """Where to ask which models there are."""
        return f"{self.address}/models"

    @property
    @abstractmethod
    def headers(self) -> dict[str, str]:
        """How to show the key."""

    @abstractmethod
    def payload(self, system_prompt: str, content: Sequence[Block]) -> dict[str, Any]:
        """The request in the service's own format."""

    @abstractmethod
    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        """The text of an answer, and whether it was cut off for want of tokens."""

    @abstractmethod
    def read_usage(self, data: dict[str, Any]) -> Usage:
        """What an answer took. Nothing when the service does not say."""

    @abstractmethod
    def read_models(self, data: Any) -> list[str]:
        """The models the service lists, without those it says cannot read a page."""

    def rate_limit(self, response: "Response") -> ApiError:
        """What it means when the service says we ask too much."""
        return RateLimitError(service_message(response), retry_after(response))

    # What they share.

    def request_scripts(
        self,
        system_prompt: str,
        content: Sequence[Block],
        cancel_check: CancelCheck | None = None,
        sit_out_limit: bool = True,
    ) -> str:
        """The model's answer. Raises ApiError when there is none to be had.

        Without sit_out_limit a rate limit is handed back at once instead of
        waited for, because another key may be free.
        """
        wait = self.patience.first_wait
        problem = TryAgainError("")
        for attempt in range(1, self.patience.attempts + 1):
            _stop_if(cancel_check)
            try:
                return self._ask({**self.payload(system_prompt, content), **self.extra})
            except TryAgainError as error:
                if isinstance(error, RateLimitError) and not sit_out_limit:
                    raise ApiError(
                        tr(
                            "service-limiting-how-often-key",
                            name=self.name,
                            explanation=error.explanation,
                        ),
                        key_exhausted=True,
                    ) from error
                problem = error
            if attempt < self.patience.attempts:
                seconds = min(max(wait, problem.wait), _LONGEST_WAIT)
                if self.on_wait:
                    self.on_wait(seconds)
                _sleep(seconds, cancel_check)
                wait *= 2
        raise ApiError(
            tr(
                "service-request-failed-after-attempts",
                attempts=self.patience.attempts,
                problem=problem,
            ),
            key_exhausted=True,
        ) from problem

    def _ask(self, payload: dict[str, Any]) -> str:
        import requests  # here, because loading it would make the app start 0.15 s later

        try:
            response = requests.post(
                self.url, headers=self.headers, json=payload, timeout=self.patience.answer
            )
        except requests.RequestException as error:
            raise TryAgainError(
                tr("service-network-error", error=error, no_connection=NO_CONNECTION)
            ) from error
        if response.status_code != 200:
            raise self._refusal(response)
        try:
            data = response.json()
            self.used = self.used.plus(self.read_usage(data))  # half an answer is paid too
            text, cut_off = self.read_answer(data)
        except ValueError as error:
            raise ApiError(tr("service-returned-unreadable-response", name=self.name)) from error
        if cut_off:
            raise self.cut_off(text)
        if not text.strip():
            # A hiccup: moments later there is an answer.
            raise TryAgainError(tr("service-returned-empty-response", name=self.name))
        return text

    def cut_off(self, text: str) -> ApiError:
        """Half a script looks like a whole one: its pages would be saved and the rest lost
        without a word. Asking again would stop at the same place."""
        if text.strip():
            return ApiError(tr("service-ran-out-its-token", name=self.name))
        return ApiError(tr("service-used-up-batchs-token", name=self.name))

    def _refusal(self, response: "Response") -> ApiError:
        status, explanation = response.status_code, service_message(response)
        if status == 429:
            return self.rate_limit(response)
        if status in _BUSY:
            return TryAgainError(tr("service-http", status=status, http_hint=http_hint(status)))
        if status in (401, 403):
            # 403 is a key without access to this model, which another key may have.
            return ApiError(
                tr("service-rejected-api-key-check", name=self.name, explanation=explanation),
                key_exhausted=True,
            )
        if status == 402:
            theirs = tr("service-explanation", name=self.name, explanation=explanation)
            return ApiError(
                tr("service-your-account-has-no", name=self.name, advice="", theirs=theirs),
                key_exhausted=True,
            )
        if status == 404:
            return ApiError(tr("service-does-not-have-model", name=self.name, model=self.model))
        if status == 400:
            return ApiError(tr("service-rejected-request", name=self.name, explanation=explanation))
        return ApiError(
            tr(
                "service-request-failed-http",
                name=self.name,
                status=status,
                explanation=explanation,
                http_hint=http_hint(status),
            )
        )

    def list_models(self, known: Models) -> list[str]:
        """The models this key can use to read pages. known says which names those have."""
        import requests

        try:
            response = requests.get(self.models_url, headers=self.headers, timeout=_LIST_TIMEOUT)
        except requests.RequestException as error:
            raise ApiError(tr("service-could-not-reach-service", error=error)) from error
        status = response.status_code
        if status in (401, 403):
            raise ApiError(tr("service-service-rejected-api-key", http_hint=http_hint(status)))
        if status != 200:
            raise ApiError(
                tr(
                    "service-service-returned-http",
                    status=status,
                    service_message=service_message(response),
                    http_hint=http_hint(status),
                )
            )
        try:
            models = known.usable(self.read_models(response.json()))
        except ValueError as error:
            raise ApiError(tr("service-service-returned-unreadable-model")) from error
        if not models:
            raise ApiError(tr("service-service-returned-no-usable"))
        return models


def _stop_if(cancel_check: CancelCheck | None) -> None:
    if cancel_check and cancel_check():
        raise CancelledError


def _sleep(seconds: float, cancel_check: CancelCheck | None) -> None:
    """Wait, looking every second whether the reader has had enough."""
    waited = 0.0
    while waited < seconds:
        _stop_if(cancel_check)
        time.sleep(1.0)
        waited += 1.0
