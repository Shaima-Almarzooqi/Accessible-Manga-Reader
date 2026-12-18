"""Asking a service to read pages, whichever service it is.

ServiceClient holds what the services have in common: sending, waiting, asking
again, and saying what went wrong. A subclass per protocol only knows how a
request is written and how an answer is read.
"""

import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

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
_ANSWER_TIMEOUT = 600
_LIST_TIMEOUT = 30


@dataclass(frozen=True)
class Patience:
    """How often to ask, and how many seconds to wait before the second time."""

    attempts: int = 5
    first_wait: float = 10.0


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
    ) -> None:
        self.name = name
        self.address = address.strip().rstrip("/")
        self.key = key
        self.model = model
        self.max_tokens = max_tokens
        self.patience = patience or Patience()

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
        payload = self.payload(system_prompt, content)
        wait = self.patience.first_wait
        problem = TryAgainError("")
        for attempt in range(1, self.patience.attempts + 1):
            _stop_if(cancel_check)
            try:
                return self._ask(payload)
            except TryAgainError as error:
                if isinstance(error, RateLimitError) and not sit_out_limit:
                    raise ApiError(
                        f"{self.name} is limiting how often this key may be used right now. "
                        f"{error.explanation}",
                        key_exhausted=True,
                    ) from error
                problem = error
            if attempt < self.patience.attempts:
                _sleep(min(max(wait, problem.wait), _LONGEST_WAIT), cancel_check)
                wait *= 2
        raise ApiError(
            f"Request failed after {self.patience.attempts} attempts. Last error: {problem}. "
            "Your progress is saved; use Process again to resume.",
            key_exhausted=True,
        ) from problem

    def _ask(self, payload: dict[str, Any]) -> str:
        import requests  # here, because loading it would make the app start 0.15 s later

        try:
            response = requests.post(
                self.url, headers=self.headers, json=payload, timeout=_ANSWER_TIMEOUT
            )
        except requests.RequestException as error:
            raise TryAgainError(f"network error: {error}. {NO_CONNECTION}") from error
        if response.status_code != 200:
            raise self._refusal(response)
        try:
            text, cut_off = self.read_answer(response.json())
        except ValueError as error:
            raise ApiError(f"{self.name} returned an unreadable response.") from error
        if cut_off:
            raise self._cut_off(text)
        if not text.strip():
            # A hiccup: upstream saw Gemini answer well moments later.
            raise TryAgainError(f"{self.name} returned an empty response.")
        return text

    def _cut_off(self, text: str) -> ApiError:
        """Half a script looks like a whole one: its pages would be saved and the rest lost
        without a word. Asking again would stop at the same place."""
        if text.strip():
            return ApiError(
                f"{self.name} ran out of its token allowance partway through this batch, so the "
                "script is incomplete. Lower Pages per request in Settings."
            )
        return ApiError(
            f"{self.name} used up this batch's token allowance before writing any of the script. "
            "Lower Pages per request in Settings."
        )

    def _refusal(self, response: "Response") -> ApiError:
        status, explanation = response.status_code, service_message(response)
        if status == 429:
            return self.rate_limit(response)
        if status in _BUSY:
            return TryAgainError(f"HTTP {status}. {http_hint(status)}")
        if status in (401, 403):
            # 403 is a key without access to this model, which another key may have.
            return ApiError(
                f"{self.name} rejected the API key. Check the API keys for this service in "
                f"Settings: {explanation}",
                key_exhausted=True,
            )
        if status == 404:
            return ApiError(
                f"{self.name} does not have a model called '{self.model}'. Use the Refresh model "
                "list button in Settings to see what your key can use."
            )
        if status == 400:
            return ApiError(f"{self.name} rejected the request: {explanation}")
        return ApiError(
            f"{self.name} request failed: HTTP {status}. {explanation} {http_hint(status)}"
        )

    def list_models(self, known: Models) -> list[str]:
        """The models this key can use to read pages. known says which names those have."""
        import requests

        try:
            response = requests.get(self.models_url, headers=self.headers, timeout=_LIST_TIMEOUT)
        except requests.RequestException as error:
            raise ApiError(f"Could not reach the service: {error}") from error
        status = response.status_code
        if status in (401, 403):
            raise ApiError(f"The service rejected the API key. {http_hint(status)}")
        if status != 200:
            raise ApiError(
                f"The service returned HTTP {status}: {service_message(response)} "
                f"{http_hint(status)}"
            )
        try:
            models = known.usable(self.read_models(response.json()))
        except ValueError as error:
            raise ApiError("The service returned an unreadable model list.") from error
        if not models:
            raise ApiError("The service returned no usable models.")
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
