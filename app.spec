# How the app is packaged: pyinstaller app.spec
#
# One folder with two programs: the app with its windows, and amr.exe for a command prompt.
# Windows gives a program either windows or a place to print, so one cannot be both.
# ARCH, x64 or arm64, goes in the name of the app.

import os

from PyInstaller.utils.hooks import collect_all, collect_data_files

NAME = f"AccessibleMangaReader-{os.environ.get('ARCH', 'x64')}"
ICON = "assets/AccessibleMangaReader.ico"

datas = [(ICON, "assets"), ("data", "data"), ("locale", "locale")]
datas += collect_data_files("language_tags")
binaries, hidden = [], []
for package in ("espeakng_loader", "kokoro_onnx"):
    files, libraries, imports = collect_all(package)
    datas += files
    binaries += libraries
    hidden += imports


def program(script, name, console, left_out):
    """Never compressed with UPX: that slows the start, and virus scanners distrust it."""
    parts = Analysis(
        [script], datas=datas, binaries=binaries, hiddenimports=hidden, excludes=left_out
    )
    file = EXE(
        PYZ(parts.pure),
        parts.scripts,
        exclude_binaries=True,
        name=name,
        console=console,
        icon=ICON,
        upx=False,
    )
    return file, parts.binaries, parts.datas


# tkinter would only be dead weight.
COLLECT(
    *program("main.py", NAME, console=False, left_out=["tkinter"]),
    *program("command_line.py", "amr", console=True, left_out=["tkinter", "wx"]),
    name=NAME,
    upx=False,
)
