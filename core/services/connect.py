"""From what the reader chose in Settings to a service that answers."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from . import api_keys, catalog
from .anthropic import AnthropicClient
from .client import Patience, ServiceClient
from .errors import ApiError
from .gemini import GeminiClient
from .openai import OpenAIClient
from .rotation import RotatingClient

PROTOCOLS: dict[str, type[ServiceClient]] = {
    "gemini": GeminiClient,
    "anthropic": AnthropicClient,
    "openai": OpenAIClient,
}

_NO_KEY = {
    "gemini": (
        "No Gemini API key is set. Get a free key at aistudio.google.com and enter it in Settings."
    ),
    "openrouter": (
        "No OpenRouter API key is set. Sign up free at openrouter.ai (no credit card needed), "
        "create a key, and enter it in Settings."
    ),
    "custom": (
        "No API key is set for this service. Enter one in Settings, or switch the AI service."
    ),
}


def _client(service: str, address: str, key: str, **options: Any) -> ServiceClient:
    """address is only used for a service that has none of its own."""
    chosen = catalog.SERVICES[service]
    name = catalog.name(service, address)
    return PROTOCOLS[chosen.protocol](name, chosen.address or address, key, **options)


def create_client(settings: Mapping[str, Any], patience: Patience | None = None) -> RotatingClient:
    """A client for the chosen service and model. Raises ApiError for what is still missing."""
    service = settings["provider"]
    chosen = catalog.SERVICES[service]
    address = (settings.get(f"{service}_base_url") or "").strip()
    keys = api_keys.for_service(settings, service)
    if not keys:
        missing = _NO_KEY.get(
            service,
            f"No {chosen.name} API key is set. Enter one in Settings, or switch the AI service.",
        )
        variable = catalog.key_variable(service, address)
        raise ApiError(
            f"{missing} Or put it in the environment variable {variable} and start the app again."
        )
    model = settings[f"{service}_model"]
    if not model:
        raise ApiError(
            "No model is set for this service. Enter one in Settings, or use Refresh model list."
        )
    if chosen.needs_address and not address:
        raise ApiError(
            "This service needs an endpoint URL. Enter it in Settings "
            "(for example https://api.groq.com/openai/v1)."
        )
    return RotatingClient(
        [
            _client(
                service,
                address,
                key,
                model=model,
                max_tokens=int(settings["max_tokens"]),
                patience=patience,
            )
            for key in keys
        ]
    )


def fetch_models(service: str, key: str, address: str = "") -> list[str]:
    """The models the service lists for this key."""
    if not key:
        raise ApiError("Enter the API key for this service first, then refresh the model list.")
    chosen = catalog.SERVICES[service]
    if chosen.needs_address and not address.strip():
        raise ApiError(
            "Enter the endpoint URL for this service first, then refresh the model list."
        )
    return _client(service, address, key).list_models(chosen.models)


@dataclass(frozen=True)
class KeyCheck:
    position: int
    accepted: bool
    detail: str


def check_keys(service: str, keys: Sequence[str], address: str = "") -> list[KeyCheck]:
    """Try each key by asking for the list of models, which costs nothing.

    No result holds the key itself: these are read out loud, and its place in the
    list is enough to find it.
    """
    results = []
    for position, key in enumerate(keys, start=1):
        try:
            models = fetch_models(service, key, address)
            results.append(KeyCheck(position, True, f"{len(models)} models"))
        except ApiError as error:
            results.append(KeyCheck(position, False, str(error)))
    return results


def describe_key_check(results: Sequence[KeyCheck]) -> str:
    """The results as lines to read out.

    "Accepted" and not "working": a key with nothing left for today passes too.
    """
    if not results:
        return "No API keys are saved for this service."
    accepted = sum(result.accepted for result in results)
    lines = [
        f"{accepted} of {len(results)} keys accepted. This does not check how much quota a key "
        "has left."
    ]
    for result in results:
        verdict = "accepted" if result.accepted else "not accepted"
        lines.append(f"Key {result.position}: {verdict}. {result.detail}")
    return "\n".join(lines)
