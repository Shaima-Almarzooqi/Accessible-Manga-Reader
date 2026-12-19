"""Who the app is and where it keeps its files."""

import contextlib
import os
from pathlib import Path

from . import data

APP_NAME = "Accessible Manga Reader"
APP_VERSION = "1.1.0"

# The project on GitHub.
PROJECT_URL = f"https://github.com/{data.text('project').strip()}"
RELEASES_URL = f"https://api.github.com/repos/{data.text('project').strip()}/releases"

# Earlier names, whose folder is taken over so books and settings survive.
LEGACY_APP_NAMES = ("PanelReader",)


def _app_dir_for(name: str) -> Path:
    if appdata := os.environ.get("APPDATA"):
        return Path(appdata) / name
    return Path.home() / f".{name.replace(' ', '-').lower()}"


def data_dir() -> Path:
    """The app's own folder, made on first use."""
    path = _app_dir_for(APP_NAME)
    if not path.exists():
        for legacy in map(_app_dir_for, LEGACY_APP_NAMES):
            if legacy.is_dir():
                # In use or not ours to move: the app starts empty instead.
                with contextlib.suppress(OSError):
                    legacy.rename(path)
                    break
    path.mkdir(parents=True, exist_ok=True)
    return path


def books_dir() -> Path:
    path = data_dir() / "books"
    path.mkdir(exist_ok=True)
    return path
