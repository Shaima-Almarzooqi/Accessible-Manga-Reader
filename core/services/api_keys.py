"""Where the app finds the key for a service: in Settings, or in the environment.

A key saved in Settings goes first, because somebody put it there for this app.
Without one the app reads the environment variable other programs use for the
same service, so a reader who keeps keys there has nothing to enter or save.
"""

import os
from collections.abc import Mapping, Sequence
from typing import Any

from core.texts import tr

from . import catalog


def from_environment(service: str, url: str = "") -> str:
    return os.environ.get(catalog.key_variable(service, url), "").strip()


def usable(service: str, saved: Sequence[str], url: str = "") -> list[str]:
    """The keys to try, in order. Empty when this service cannot be used yet."""
    if keys := [key for key in saved if key.strip()]:
        return keys
    if key := from_environment(service, url):
        return [key]
    if catalog.SERVICES[service].needs_address and catalog.is_local(url):
        # The server asks for none, but the request needs something to send.
        return ["local"]
    return []


def for_service(settings: Mapping[str, Any], service: str) -> list[str]:
    """The keys to try for a service, given the app's settings."""
    return usable(
        service,
        settings.get(f"{service}_api_keys") or [],
        settings.get(f"{service}_base_url") or "",
    )


def describe(position: int, key: str | None) -> str:
    """A line for the key list: its place, and enough of its end to tell two apart.

    The place is what messages refer to. A key too short to show an end of is
    listed by place alone, so the whole key is never read out.
    """
    key = (key or "").strip()
    return (
        tr("service-key-ending", position=position, end=key[-4:])
        if len(key) >= 8
        else tr("service-key", position=position)
    )
