"""Fetches an update."""

import hashlib
from collections.abc import Callable
from pathlib import Path

from core import config
from core.texts import tr

from .releases import Asset


def _folder() -> Path:
    path = config.data_dir() / "updates"
    path.mkdir(exist_ok=True)
    return path


def download(
    asset: Asset, on_progress: Callable[[int], None], cancelled: Callable[[], bool]
) -> Path | None:
    """Where it is now, or None when the reader stopped it. on_progress gets the percentage.

    It only gets its own name when all of it is there, so half a file is never run.
    """
    import requests

    target = _folder() / asset.name
    partial = target.with_name(target.name + ".part")
    try:
        with (
            requests.get(asset.url, stream=True, timeout=60) as response,
            partial.open("wb") as file,
        ):
            response.raise_for_status()
            total = int(response.headers.get("Content-Length") or asset.size)
            for block in response.iter_content(chunk_size=256 * 1024):
                if cancelled():
                    return None
                file.write(block)
                if total:
                    on_progress(min(100, file.tell() * 100 // total))
        if asset.size and partial.stat().st_size != asset.size:
            raise OSError(tr("update-download-did-not-arrive"))
        with partial.open("rb") as file:
            found = hashlib.file_digest(file, "sha256").hexdigest()
        if asset.sha256 and found != asset.sha256:
            raise OSError(tr("update-download-another-file"))
        partial.replace(target)
        return target
    finally:
        partial.unlink(missing_ok=True)
