"""From what the reader chose in Settings to a service that answers."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from core.texts import tr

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
    "gemini": (tr("service-no-gemini-api-key")),
    "openrouter": (tr("service-no-openrouter-api-key")),
    "custom": (tr("service-no-api-key-set")),
}


# Google takes its time, and refuses when it is busy with who pays more.
_FOR_LESS = Patience(attempts=8, answer=1200.0)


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
            tr("service-no-key", name=chosen.name),
        )
        variable = catalog.key_variable(service, address)
        raise ApiError(
            tr("service-or-put-environment-variable", missing=missing, variable=variable)
        )
    model = settings[f"{service}_model"]
    if not model:
        raise ApiError(tr("service-no-model-set-service"))
    if chosen.needs_address and not address:
        raise ApiError(tr("service-service-needs-endpoint-url"))
    # Who brings patience of their own has somebody waiting for the answer: not for a slow one.
    cheaper = settings["pace"] == "cheaper"
    says = {} if cheaper and patience else catalog.pace(service, model, settings["pace"])
    if cheaper and says:
        patience = _FOR_LESS
    return RotatingClient(
        [
            _client(
                service,
                address,
                key,
                model=model,
                max_tokens=int(settings["max_tokens"]),
                patience=patience,
                thinking=chosen.models.thinking.get(model, ""),
                extra=says,
            )
            for key in keys
        ]
    )


def fetch_models(service: str, key: str, address: str = "") -> list[str]:
    """The models the service lists for this key."""
    if not key:
        raise ApiError(tr("service-enter-api-key-service"))
    chosen = catalog.SERVICES[service]
    if chosen.needs_address and not address.strip():
        raise ApiError(tr("service-enter-endpoint-url-service"))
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
            results.append(KeyCheck(position, True, tr("service-models", models=len(models))))
        except ApiError as error:
            results.append(KeyCheck(position, False, str(error)))
    return results


def describe_key_check(results: Sequence[KeyCheck]) -> str:
    """The results as lines to read out.

    "Accepted" and not "working": a key with nothing left for today passes too.
    """
    if not results:
        return tr("service-no-api-keys-saved")
    accepted = sum(result.accepted for result in results)
    lines = [tr("service-keys-accepted-does-not", accepted=accepted, results=len(results))]
    for result in results:
        line = "service-key-accepted" if result.accepted else "service-key-not-accepted"
        lines.append(tr(line, position=result.position, detail=result.detail))
    return "\n".join(lines)
