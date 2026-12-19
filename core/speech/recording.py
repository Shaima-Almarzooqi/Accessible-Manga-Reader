"""Reads lines aloud into an MP3, from the first to the last."""

import os
import tempfile
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from pathlib import Path

from core import diagnostics
from core.services.errors import CancelledError
from core.texts import tr

from .audio import Mp3, Sound
from .voices import SpeechError, Stopped, Voice

# Called with a sentence for the reader, the pieces that are done, and the pieces to do.
Progress = Callable[[str, int, int], None]


def record(
    lines: list[str],
    voice: Voice,
    path: Path,
    on_progress: Progress,
    stopped: Stopped,
    keep_a_part: Callable[[], bool],
) -> float | None:
    """The seconds that were saved, or None when the reader stopped it and kept nothing.

    The file gets its place when it is complete, so whatever happens, what was there stays. After
    a stop the part until then is saved when the reader wants that.
    """
    if not lines:
        raise SpeechError(tr("speech-there-no-processed-pages"))
    texts = voice.split(lines)
    total = len(texts) + 1  # the last step is saving
    on_progress(voice.starting, 0, total)
    unfinished = _beside(path)
    pool = ThreadPoolExecutor(voice.workers)
    tasks = [pool.submit(voice.speak, text, stopped) for text in texts]
    mp3: Mp3 | None = None
    try:
        with unfinished.open("wb") as file:
            for done, task in enumerate(tasks, 1):
                sound = _result(task, stopped)
                if sound is None:
                    break
                mp3 = mp3 or Mp3(sound.rate)
                file.write(mp3.add(sound))
                on_progress(tr("speech-percent-done", done=done * 100 // len(texts)), done, total)
            if not mp3 or (stopped() and not keep_a_part()):
                return None
            message = "speech-saving-completed-audio" if stopped() else "speech-saving-audio-file"
            on_progress(tr(message), len(texts), total)
            file.write(mp3.end())
        unfinished.replace(path)
        diagnostics.write("audio", "saved", file=path.name, seconds=mp3.seconds, stopped=stopped())
        return mp3.seconds
    finally:
        # What is being spoken now cannot be broken off, and nobody waits for it.
        pool.shutdown(wait=False, cancel_futures=True)
        unfinished.unlink(missing_ok=True)


def _result(task: "Future[Sound]", stopped: Stopped) -> Sound | None:
    """None when the reader stopped it before this piece was done. Looks for that all the time,
    because a piece takes minutes."""
    while not wait([task], timeout=0.2).done:
        if stopped():
            return None
    try:
        return task.result()
    except CancelledError:
        return None


def _beside(path: Path) -> Path:
    """On the same disk, or it could not be moved into its place in one go."""
    handle, name = tempfile.mkstemp(
        prefix=".accessible-manga-audio-", suffix=".tmp", dir=path.parent
    )
    os.close(handle)
    return Path(name)
