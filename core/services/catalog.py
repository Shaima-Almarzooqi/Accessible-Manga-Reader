"""The AI services and models the app knows: data/services.toml and data/models.toml."""

from dataclasses import dataclass, field
from urllib.parse import urlsplit

from core import data

RECOMMENDED = " (recommended)"


@dataclass(frozen=True)
class Models:
    """The models to suggest for one purpose."""

    default: str
    suggested: list[str]
    recommended: str = ""
    retired: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Address:
    """A service that speaks OpenAI's protocol, offered by name."""

    name: str
    url: str
    key_variable: str = ""


@dataclass(frozen=True)
class Service:
    name: str
    label: str
    key_variable: str
    models: Models
    needs_address: bool = False
    addresses: tuple[Address, ...] = ()


_MODELS = {name: Models(**entry) for name, entry in data.load("models").items()}


def _service(name: str, entry: dict[str, object]) -> Service:
    addresses = entry.pop("addresses", [])
    assert isinstance(addresses, list)
    return Service(
        **entry,  # type: ignore[arg-type]
        models=_MODELS[name],
        addresses=tuple(Address(**address) for address in addresses),
    )


SERVICES = {name: _service(name, entry) for name, entry in data.load("services").items()}
SPEECH = _MODELS["speech"]


def key_variable(service: str, url: str = "") -> str:
    """The environment variable that holds the key for a service, or for its address."""
    chosen = SERVICES[service]
    host = urlsplit(url).hostname
    for address in chosen.addresses:
        # The whole host has to match, so a lookalike never gets somebody's key.
        if address.key_variable and urlsplit(address.url).hostname == host:
            return address.key_variable
    return chosen.key_variable


def name(service: str, url: str = "") -> str:
    """What messages call a service. One of the reader's own goes by its address."""
    chosen = SERVICES[service]
    server = urlsplit(url).netloc
    known = (address.name for address in chosen.addresses if urlsplit(address.url).netloc == server)
    return chosen.name or next(known, server)


def is_local(url: str) -> bool:
    """Whether the address is a server on this computer, which asks for no key."""
    try:
        host = urlsplit((url or "").strip()).hostname
    except ValueError:
        return False
    return host in ("localhost", "127.0.0.1", "0.0.0.0", "::1")


def model_label(service: str, model: str) -> str:
    """How a model is shown in Settings."""
    marked = bool(model) and SERVICES[service].models.recommended == model
    return model + RECOMMENDED if marked else model


def model_from_label(text: str) -> str:
    """The model behind a label. The box can be typed in, so it may be a plain name too."""
    return (text or "").strip().removesuffix(RECOMMENDED).strip()
