"""Where the app finds the key for a service: in Settings, or in the environment.

A key saved in Settings goes first, because somebody put it there for this app.
Without one the app reads the environment variable other programs use for the
same service, so a reader who keeps keys there has nothing to enter or save.
"""

import os
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

from . import config

VARIABLES = {
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}

# For a service the reader set up: named after whoever runs it. The host has to
# match exactly, so a lookalike address never gets somebody's key.
VARIABLES_BY_HOST = {
    "api.groq.com": "GROQ_API_KEY",
    "api.mistral.ai": "MISTRAL_API_KEY",
    "api.together.xyz": "TOGETHER_API_KEY",
}
VARIABLE_FOR_OTHERS = "CUSTOM_API_KEY"


def variable(service: str, base_url: str = "") -> str:
    """The environment variable that holds the key for this service."""
    if service in VARIABLES:
        return VARIABLES[service]
    return VARIABLES_BY_HOST.get(urlsplit(base_url).hostname or "", VARIABLE_FOR_OTHERS)


def from_environment(service: str, base_url: str = "") -> str:
    return os.environ.get(variable(service, base_url), "").strip()


def usable(service: str, saved: Sequence[str], base_url: str = "") -> list[str]:
    """The keys to try, in order. Empty when this service cannot be used yet."""
    if keys := [key for key in saved if key.strip()]:
        return keys
    if key := from_environment(service, base_url):
        return [key]
    if service == "custom" and config.is_local_endpoint(base_url):  # type: ignore[no-untyped-call]
        # A model server on this computer asks for none, but the request needs one.
        return ["local"]
    return []


def for_service(settings: Mapping[str, Any], service: str) -> list[str]:
    """The keys to try for a service, given the app's settings."""
    return usable(
        service,
        settings.get(f"{service}_api_keys") or [],
        settings.get(f"{service}_base_url") or "",
    )
