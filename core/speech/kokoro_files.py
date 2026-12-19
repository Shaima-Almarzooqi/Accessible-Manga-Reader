"""The files Kokoro speaks with: some 196 MB, downloaded once into the folder of the app."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from core import config, data
from core.services.errors import CancelledError
from core.texts import tr

from .voices import SpeechError, Stopped

_DATA = data.load("speech")["kokoro"]
VERSION: str = _DATA["version"]


@dataclass(frozen=True)
class File:
    name: str
    size: int
    sha256: str
    url: str


FILES = [File(**entry) for entry in _DATA["files"]]


def folder() -> Path:
    path = config.data_dir() / "models" / "kokoro" / f"v{VERSION}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def download_size() -> int:
    return sum(file.size for file in FILES)


def _manifest() -> dict[str, object]:
    """Written when every file has been checked, because that takes too long at every start."""
    return {"version": VERSION, "files": {file.name: file.sha256 for file in FILES}}


def are_there() -> bool:
    try:
        manifest = json.loads((folder() / "manifest.json").read_text(encoding="utf-8"))
        sizes = [(folder() / file.name).stat().st_size for file in FILES]
    except (OSError, ValueError):
        return False
    return bool(manifest == _manifest() and sizes == [file.size for file in FILES])


def download(on_progress: Callable[[int], None], stopped: Stopped) -> None:
    """on_progress gets the percentage of all files together. Raises SpeechError when it fails and
    CancelledError when the reader stopped it. Nothing gets its own name before everything is
    there, so a model never ends up with half the voices."""
    import requests

    if are_there():
        return
    parts = {file: folder() / f"{file.name}.download" for file in FILES}
    done = 0
    try:
        for file, part in parts.items():
            found = hashlib.sha256()
            answer = requests.get(file.url, stream=True, timeout=60)
            with answer as response, part.open("wb") as target:
                response.raise_for_status()
                for block in response.iter_content(chunk_size=1024 * 1024):
                    if stopped():
                        raise CancelledError
                    target.write(block)
                    found.update(block)
                    done += len(block)
                    on_progress(min(100, done * 100 // download_size()))
            if part.stat().st_size != file.size:
                raise SpeechError(tr("speech-kokoro-model-file-was"))
            if found.hexdigest() != file.sha256:
                raise SpeechError(tr("speech-kokoro-model-file-did"))
        for file, part in parts.items():
            part.replace(folder() / file.name)
        (folder() / "manifest.json").write_text(json.dumps(_manifest(), indent=2), "utf-8")
    except (OSError, requests.RequestException) as error:
        raise SpeechError(tr("speech-kokoro-model-voice-files", error=error)) from error
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)
