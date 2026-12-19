"""Puts an update in the place of this copy, which has to be closed for it."""

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from core.texts import tr

from .copies import Kind

# A batch file, because it outlives the app. The old copy is only deleted when the new one is in
# its place, and is put back when that fails.
_SWAP = """@echo off
if exist "%AMR_OLD%" rmdir /s /q "%AMR_OLD%"
rem The folder cannot move until the app has closed. Try for half a minute.
set AMR_TRIES=30
:again
ping -n 2 127.0.0.1 >nul
move "%AMR_FOLDER%" "%AMR_OLD%" >nul 2>nul
if not errorlevel 1 goto :moved
set /a AMR_TRIES-=1
if %AMR_TRIES% gtr 0 goto :again
goto :failed
:moved
move "%AMR_NEW%" "%AMR_FOLDER%" >nul
if errorlevel 1 goto :restore
rmdir /s /q "%AMR_OLD%"
start "" "%AMR_PROGRAM%"
goto :done
:restore
move "%AMR_OLD%" "%AMR_FOLDER%" >nul
:failed
start "" "%AMR_PROGRAM%"
:done
del "%~f0"
"""


def apply(kind: Kind, update: Path) -> None:
    """Start it. The caller closes the app: Windows locks a program that runs."""
    if kind is Kind.INSTALLED:
        # It writes in Program Files, so Windows asks the reader for permission. /OPEN is ours: see
        # installer.iss.
        subprocess.Popen([update, "/SILENT", "/NORESTART", "/OPEN=yes"], close_fds=True)
    else:
        swap_folder(update, Path(sys.executable))


def swap_folder(update: Path, program: Path) -> None:
    """Unpack the new copy beside this one, and have a script swap them when the app is gone.

    All of it is unpacked first, so a bad download is found while nothing has moved.
    """
    folder = program.parent
    unpacked, old = (folder.with_name(folder.name + ending) for ending in (".new", ".old"))
    shutil.rmtree(unpacked, ignore_errors=True)
    with zipfile.ZipFile(update) as archive:
        archive.extractall(unpacked)
    if not unpacked.is_dir() or not any(unpacked.iterdir()):
        raise OSError(tr("update-update-did-not-unpack"))
    script = update.with_name("finish-update.bat")
    script.write_text(_SWAP, encoding="ascii", newline="\r\n")
    # Windows reads a batch file in an old code page, so a path with an é would not be found.
    # What is handed over arrives as it is.
    paths = {"FOLDER": folder, "NEW": unpacked, "OLD": old, "PROGRAM": program}
    subprocess.Popen(
        ["cmd", "/c", f".\\{script.name}"],
        # Not where the app was started: a folder somebody stands in cannot be moved.
        cwd=script.parent,
        env={**os.environ, **{f"AMR_{name}": str(path) for name, path in paths.items()}},
        close_fds=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
