"""Reads lines aloud into an MP3, from the first to the last."""

import os
import tempfile
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from itertools import chain, count
from pathlib import Path
from typing import NamedTuple

from core import diagnostics
from core.services.errors import ApiError, CancelledError
from core.texts import tr

from .audio import Mp3, Sound
from .voices import SpeechError, Stopped, Voice

# Called with a sentence for the reader, the pieces that are done, and the pieces to do.
Progress = Callable[[str, int, int], None]


class Saved(NamedTuple):
    seconds: float
    path: Path  # where it went, which is not always where it was meant to go
    problem: str = ""  # what broke it off


def record(
    lines: list[str],
    voice: Voice,
    path: Path,
    on_progress: Progress,
    stopped: Stopped,
    keep_a_part: Callable[[], bool],
) -> Saved | None:
    """None when the reader stopped it and kept nothing.

    It takes hours, so what was recorded is not lost: not by a fault halfway, nor because the
    older file is open in a player. A part never takes the place of a file, unless the reader
    stopped it and wants that.
    """
    if not lines:
        raise SpeechError(tr("speech-there-no-processed-pages"))
    texts = voice.split(lines)
    done, total = 0, len(texts)
    on_progress(voice.starting, done, total)
    unfinished = _beside(path)
    pool = ThreadPoolExecutor(voice.workers)
    tasks = [pool.submit(voice.speak, text, stopped) for text in texts]
    mp3: Mp3 | None = None
    problem: Exception | None = None
    try:
        with unfinished.open("wb") as file:
            for task in tasks:
                sound, problem = _result(task, stopped)
                if sound is None:
                    break
                mp3 = mp3 or Mp3(sound.rate)
                file.write(mp3.add(sound))
                done += 1
                on_progress(tr("speech-percent-done", done=done * 100 // total), done, total)
            if problem and not mp3:
                raise problem
            if not mp3 or (not problem and stopped() and not keep_a_part()):
                return None
            message = (
                "speech-saving-audio-file" if done == total else "speech-saving-completed-audio"
            )
            on_progress(tr(message), done, total)
            file.write(mp3.end())
        place = _put(unfinished, _free(path) if problem else path)
        diagnostics.write("audio", "saved", file=place.name, pieces=f"{done} of {total}")
        return Saved(mp3.seconds, place, str(problem or ""))
    finally:
        # What is being spoken now cannot be broken off, and nobody waits for it.
        pool.shutdown(wait=False, cancel_futures=True)
        unfinished.unlink(missing_ok=True)


def _result(
    task: "Future[Sound]", stopped: Stopped
) -> tuple[Sound, None] | tuple[None, Exception | None]:
    """The sound, or what went wrong. Neither when the reader stopped it before this piece was
    done. Looks for that all the time, because a piece takes minutes."""
    while not wait([task], timeout=0.2).done:
        if stopped():
            return None, None
    try:
        return task.result(), None
    except CancelledError:
        return None, None
    except (ApiError, SpeechError) as error:
        return None, error


def _beside(path: Path) -> Path:
    """On the same disk, or it could not be moved into its place in one go."""
    handle, name = tempfile.mkstemp(
        prefix=".accessible-manga-audio-", suffix=".tmp", dir=path.parent
    )
    os.close(handle)
    return Path(name)


def _put(file: Path, path: Path) -> Path:
    """Where it went: Windows does not replace a file that is open."""
    try:
        return file.replace(path)
    except PermissionError:
        return file.replace(_free(path))


def _free(path: Path) -> Path:
    """The first name that is not taken: book.mp3, book (2).mp3, book (3).mp3."""
    others = (path.with_stem(f"{path.stem} ({number})") for number in count(2))
    return next(name for name in chain([path], others) if not name.exists())
