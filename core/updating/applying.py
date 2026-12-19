"""Puts an update in the place of this copy, which has to be closed for it."""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from core.texts import tr

from .copies import Kind


def apply(kind: Kind, update: Path) -> None:
    """Start it. The caller closes the app: Windows locks a program that runs."""
    if kind is Kind.INSTALLED:
        # It writes in Program Files, so Windows asks the reader for permission.
        subprocess.Popen([update, "/SILENT", "/NORESTART"], close_fds=True)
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
    script.write_text(swap_script(folder, unpacked, program, old), encoding="utf-8", newline="")
    subprocess.Popen(
        ["cmd", "/c", script], close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW
    )


def swap_script(folder: Path, unpacked: Path, program: Path, old: Path) -> str:
    """A batch file, because it outlives the app. The old copy is only deleted when the new one
    is in its place, and is put back when that fails."""
    lines = f"""@echo off
rem Wait for the app to close its own files.
ping -n 4 127.0.0.1 >nul
if exist "{old}" rmdir /s /q "{old}"
move "{folder}" "{old}" >nul
if errorlevel 1 goto :failed
move "{unpacked}" "{folder}" >nul
if errorlevel 1 goto :restore
rmdir /s /q "{old}"
start "" "{program}"
goto :done
:restore
move "{old}" "{folder}" >nul
:failed
start "" "{program}"
:done
del "%~f0"
"""
    return lines.replace("\n", "\r\n")
