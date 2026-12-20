"""A log of what the app does, for when something goes wrong. Off until the reader turns it on.

It is there to be sent to somebody who can help, so a key is never in it: none that the app
uses, and nothing that looks like one.
"""

import contextlib
import logging
import re
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from . import config

MAX_FILES = 5
MAX_BYTES = 2 * 1024 * 1024

_REMOVED = "[key removed]"
_LIKE_A_KEY = re.compile(
    r"""
      \b (api[_-]?key | x-goog-api-key | x-api-key | authorization) \s*[:=]\s* (bearer\s+)? \S+
    | \b bearer \s+ [\w.-]{10,}
    | (sk- | AIza | fw_ | tgp_) [\w-]{10,}
    """,
    re.VERBOSE | re.IGNORECASE,
)
_keys: set[str] = set()


def hide(key: str) -> None:
    """Keep this key out of the log, whatever it looks like. Not a word such as "none", which a
    server on this computer is happy with, and which would go out of every line."""
    if len(key) > 7:
        _keys.add(key)


def redact(text: str) -> str:
    for key in tuple(_keys):  # another thread can add one meanwhile
        text = text.replace(key, _REMOVED)
    return _LIKE_A_KEY.sub(_REMOVED, text)


class _Lines(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


class _LogFile(logging.FileHandler):
    """Stops when it is full. What goes wrong in writing it, logging keeps to itself."""

    def emit(self, record: logging.LogRecord) -> None:
        if self.stream and self.stream.tell() < MAX_BYTES:
            super().emit(record)


_log = logging.getLogger("accessible-manga-reader")
_log.setLevel(logging.INFO)
_log.propagate = False
_log.disabled = True


def logs_dir() -> Path:
    path = config.data_dir() / "logs"
    path.mkdir(exist_ok=True)
    return path


def start(settings: Mapping[str, Any]) -> None:
    """On or off, as the settings say. Also after a change of those, so nobody has to open the
    app again to get a log of what goes wrong now."""
    files = [handler for handler in _log.handlers if isinstance(handler, _LogFile)]
    if not settings["detailed_log"]:
        _log.disabled = True
        for file in files:
            _log.removeHandler(file)
            with contextlib.suppress(OSError):  # the disk can be full
                file.close()
        return
    if not files:
        try:
            _open()
        except OSError:
            return  # no log is better than no app
    _log.disabled = False
    write("log", "started", version=config.APP_VERSION, provider=settings["provider"])


def _open() -> None:
    folder = logs_dir()
    file = _LogFile(folder / time.strftime("log-%Y-%m-%d-%H%M%S.txt"), encoding="utf-8")
    file.setFormatter(_Lines("%(asctime)s  %(message)s", "%H:%M:%S"))
    _log.addHandler(file)
    for old in sorted(folder.glob("log-*.txt"))[:-MAX_FILES]:
        old.unlink()


def write(area: str, event: str, **fields: object) -> None:
    """One thing that happened. area is the part of the app, such as processing or audio."""
    _log.info("%s", _line(area, event, fields))


def failure(area: str, event: str, error: BaseException, **fields: object) -> None:
    """One thing that went wrong, with the place in the code."""
    _log.error("%s", _line(area, event, fields), exc_info=error)


def _line(area: str, event: str, fields: dict[str, object]) -> str:
    said = (
        f"{name}={round(value, 2) if isinstance(value, float) else value}"
        for name, value in sorted(fields.items())
    )
    return f"{area:<10} {event:<26} {' '.join(said)}"
