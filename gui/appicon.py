"""The icon of the app, for every window with a title bar."""

import sys
from pathlib import Path

import wx

# In the packaged app PyInstaller says where the files are.
_FOLDER = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent)) / "assets"


def apply_to(frame: wx.TopLevelWindow) -> None:
    frame.SetIcon(wx.Icon(str(_FOLDER / "AccessibleMangaReader.ico"), wx.BITMAP_TYPE_ICO))
