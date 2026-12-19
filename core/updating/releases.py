"""Asks GitHub whether there is a newer release of the app."""

from dataclasses import dataclass, field
from typing import Any

from core import diagnostics

# The whole list, because /releases/latest leaves out pre-releases, and betas are those.
RELEASES_URL = "https://api.github.com/repos/Shaima-Almarzooqi/Accessible-Manga-Reader/releases"
_TIMEOUT = 5


@dataclass(frozen=True)
class Asset:
    """A file that a release offers. Its size shows whether all of it arrived, and its hash that
    it is the file that was published. GitHub leaves it out of old releases."""

    name: str
    url: str
    size: int
    sha256: str = ""


@dataclass(frozen=True)
class Update:
    version: str
    notes: str
    url: str
    assets: list[Asset] = field(default_factory=list)


def parse_version(text: str) -> tuple[int, ...] | None:
    """ "v0.10.1" becomes (0, 10, 1). None for what is no plain version number."""
    pieces = text.strip().removeprefix("v").removeprefix("V").split(".")
    return tuple(map(int, pieces)) if all(piece.isdigit() for piece in pieces) else None


def newest_release(releases: Any, current: str, include_betas: bool = True) -> Update | None:
    """The newest release in GitHub's list, or None when nothing is newer than the current one."""
    best, best_version = None, parse_version(current)
    if best_version is None or not isinstance(releases, list):
        return None
    for release in releases:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        if release.get("prerelease") and not include_betas:
            continue
        version = parse_version(release.get("tag_name") or "")
        if version and version > best_version:
            best, best_version = release, version
    if best is None:
        return None
    return Update(
        version=".".join(map(str, best_version)),
        notes=best.get("body") or "",
        url=best.get("html_url") or "",
        assets=[
            Asset(
                item["name"],
                item["browser_download_url"],
                int(item.get("size") or 0),
                (item.get("digest") or "").removeprefix("sha256:"),
            )
            for item in best.get("assets") or []
            if item.get("name") and item.get("browser_download_url")
        ],
    )


def look_for_update(current: str, include_betas: bool = True) -> Update | None:
    """None as well when GitHub cannot be reached: the app starts all the same."""
    import requests

    headers = {"Accept": "application/vnd.github+json"}
    try:
        response = requests.get(RELEASES_URL, timeout=_TIMEOUT, headers=headers)
        response.raise_for_status()
        return newest_release(response.json(), current, include_betas)
    except (requests.RequestException, ValueError) as error:
        diagnostics.failure("updates", "no answer from GitHub", error)
        return None
