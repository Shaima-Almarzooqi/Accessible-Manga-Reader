"""What can go wrong with a service, in words a reader can act on."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from requests import Response

_HINTS = {
    # 529 is Anthropic's own code for being overloaded.
    (500, 502, 503, 504, 529): (
        "This means the service's servers are temporarily overloaded or having a problem. It is "
        "not caused by your key or settings. Wait a few minutes and use Process again to resume; "
        "if it keeps happening, try again later or switch to another model or service in Settings."
    ),
    (429,): (
        "This means the service received more requests than your allowance permits. If it is a "
        "per-minute limit, increasing the delay between requests in Settings helps; if the daily "
        "allowance is used up, it resets later (Gemini's at midnight Pacific time) and Process "
        "will resume where it stopped."
    ),
    (401, 403): (
        "This means the service did not accept the API key. Check the key in Settings for missing "
        "characters, or create a new key and paste it in."
    ),
    (404,): (
        "This usually means the model name does not exist for your key. Use Refresh model list in "
        "Settings and pick one from the list."
    ),
    (400, 413, 422): (
        "This usually means the request was too large or not accepted. Lowering Pages per request "
        "in Settings often fixes it."
    ),
}

NO_CONNECTION = (
    "This means the service could not be reached at all. Check your internet connection; if it is "
    "working, the service may be briefly unreachable, so try again in a few minutes."
)


def http_hint(status: int) -> str:
    """What an HTTP status means and what to do about it, "" for one we know nothing about."""
    return next((hint for statuses, hint in _HINTS.items() if status in statuses), "")


UNEXPLAINED_LIMIT = "Rate limit exceeded."


def service_error(response: "Response") -> dict[str, Any]:
    """The error as the service describes it. Empty when the answer has another shape."""
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return {}
    return error if isinstance(error, dict) else {}


def service_message(response: "Response") -> str:
    """The service's own sentence from an error, so nobody has to listen to JSON."""
    message = service_error(response).get("message")
    return str(message)[:400] if message else response.text[:300]


def retry_after(response: "Response") -> float:
    """The seconds a service asks us to wait. The header may be missing, or hold a date."""
    try:
        return float(response.headers.get("Retry-After", ""))
    except ValueError:
        return 0.0


class ApiError(Exception):
    """A request failed for good. The message is meant for the reader.

    key_exhausted: it is about this key, so another key may do better.
    """

    def __init__(self, message: str, key_exhausted: bool = False) -> None:
        super().__init__(message)
        self.key_exhausted = key_exhausted


class CancelledError(ApiError):
    """The reader stopped it, so nothing went wrong."""

    def __init__(self) -> None:
        super().__init__("Cancelled.")


class TryAgainError(ApiError):
    """Nothing is wrong with the request, so asking again can work.

    wait: how many seconds the service asks for, if it does.
    """

    def __init__(self, message: str, wait: float = 0.0) -> None:
        super().__init__(message)
        self.wait = wait


class RateLimitError(TryAgainError):
    """Too many requests for now. Another key may be free at once.

    explanation: the service's own words, without ours around them.
    """

    def __init__(self, explanation: str, wait: float = 0.0) -> None:
        super().__init__(f"rate limit: {explanation}. {http_hint(429)}", wait)
        self.explanation = explanation
