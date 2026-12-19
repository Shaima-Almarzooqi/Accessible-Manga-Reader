"""The AI services and models the app knows: data/services.toml and data/models.toml."""

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from core import data
from core.texts import tr

# What a model is known for, in a few words beside its name in Settings.
KNOWN_FOR = {
    "start": tr("service-model-start"),
    "best": tr("service-model-best"),
    "accurate": tr("service-model-accurate"),
    "value": tr("service-model-value"),
    "cheap": tr("service-model-cheap"),
    "free": tr("service-model-free"),
    "credit": tr("service-model-credit"),
    "open": tr("service-model-open"),
    "open-fast": tr("service-model-open-fast"),
}


@dataclass(frozen=True)
class Models:
    """The models to suggest for one purpose."""

    default: str
    suggested: list[str]
    known_for: dict[str, str] = field(default_factory=dict)
    retired: dict[str, str] = field(default_factory=dict)
    families: list[str] = field(default_factory=list)
    unfit: list[str] = field(default_factory=list)
    pictures: list[str] = field(default_factory=list)
    editors: list[str] = field(default_factory=list)
    panel_editors: list[str] = field(default_factory=list)
    paced: list[str] = field(default_factory=list)
    thinking: dict[str, str] = field(default_factory=dict)

    def usable(self, listed: list[str]) -> list[str]:
        """The models in a service's own list that can read a page, newest first. Without those
        that would be replaced by a newer one at once."""
        if not self.families:
            return listed
        kept = {
            name
            for name in listed
            if name not in self.retired
            and name.lower().startswith(tuple(self.families))
            and not any(word in name.lower() for word in self.unfit)
        }
        return sorted(kept, key=_by_version, reverse=True)


def _by_version(name: str) -> list[str | int]:
    """Compares the numbers in a name as numbers, so that 3.10 is newer than 3.9."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


@dataclass(frozen=True)
class Address:
    """A service that speaks OpenAI's protocol, offered by name."""

    name: str
    url: str
    key_variable: str = ""
    models: tuple[str, ...] = ()
    listing: str = ""


@dataclass(frozen=True)
class Service:
    name: str
    label: str
    key_variable: str
    protocol: str
    address: str
    models: Models
    addresses: tuple[Address, ...] = ()
    pictures: bool = False
    paces: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def needs_address(self) -> bool:
        """Whether the reader has to say where it is."""
        return not self.address


_MODELS = {name: Models(**entry) for name, entry in data.load("models").items()}


def _an_address(models: list[str] | None = None, **entry: str) -> Address:
    return Address(**entry, models=tuple(models or ()))


def _service(name: str, entry: dict[str, object]) -> Service:
    addresses = entry.pop("addresses", [])
    entry["label"] = tr(str(entry["label"]))
    assert isinstance(addresses, list)
    return Service(
        **entry,  # type: ignore[arg-type]
        models=_MODELS[name],
        addresses=tuple(_an_address(**address) for address in addresses),
    )


SERVICES = {name: _service(name, entry) for name, entry in data.load("services").items()}
SPEECH = _MODELS["speech"]


def _address(service: str, url: str) -> Address | None:
    """The entry for an address. The whole host has to match, so that a lookalike never gets
    somebody's key."""
    host = urlsplit(url).hostname
    known = SERVICES[service].addresses
    return next((each for each in known if urlsplit(each.url).hostname == host), None)


def suggested(service: str, url: str = "") -> list[str]:
    """The models to offer before the reader asks the service itself for its list."""
    address = _address(service, url)
    return list(address.models if address else SERVICES[service].models.suggested)


def key_variable(service: str, url: str = "") -> str:
    """The environment variable that holds the key for a service, or for its address."""
    address = _address(service, url)
    return (
        address.key_variable if address and address.key_variable else SERVICES[service].key_variable
    )


def listing(url: str) -> str:
    """What to add to the question which models there are."""
    address = _address("custom", url)
    return address.listing if address else ""


def takes_pictures(service: str, model: str) -> bool:
    """Whether a page can go there with its pictures cut out: that is many images at once."""
    chosen = SERVICES[service]
    return chosen.pictures or model in chosen.models.pictures


def pace(service: str, model: str, wanted: str) -> dict[str, str]:
    """What a request says to be answered faster, or cheaper. Nothing where that cannot be had:
    then it goes as usual."""
    chosen = SERVICES[service]
    return chosen.paces.get(wanted, {}) if model in chosen.models.paced else {}


def can_check(service: str, model: str, style: str) -> bool:
    """Whether a model makes its texts in this style better when it checks them."""
    models = SERVICES[service].models
    return model in (models.editors if style == "story" else models.panel_editors)


def was_tried(service: str, model: str) -> bool:
    """Whether a model ever told us a story, well or not. See quality/README.md."""
    models = SERVICES[service].models
    return model in {*models.known_for, *models.pictures, *models.thinking, *models.editors}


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
    """How a model is shown in Settings: its name, and what it is known for."""
    reason = SERVICES[service].models.known_for.get(model)
    return f"{model} ({KNOWN_FOR[reason]})" if reason else model


def model_from_label(text: str) -> str:
    """The model behind a label. The box can be typed in, so it may be a plain name too."""
    return (text or "").partition(" (")[0].strip()
