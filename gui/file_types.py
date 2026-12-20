"""Which files a file window shows, and asking where a new one goes."""

from pathlib import Path

import wx

from core.texts import tr


def file_type(label: str, *endings: str) -> str:
    """In the notation of wxWidgets, such as "Images (*.jpg;*.png)|*.jpg;*.png". Put | between
    several."""
    patterns = ";".join(f"*.{ending}" for ending in endings)
    return f"{label} ({patterns})|{patterns}"


ALL_FILES = file_type(tr("common-all-files"), "*")
COMICS = (
    file_type(tr("common-comics"), "cbz", "cbr", "zip", "rar", "cb7", "7z", "epub", "pdf")
    + "|"
    + ALL_FILES
)
IMAGES = (
    file_type(tr("common-images"), "jpg", "jpeg", "png", "webp", "bmp", "gif") + "|" + ALL_FILES
)


def ask_where(parent: wx.Window, question: str, name: str, files: str) -> Path | None:
    """name is what is proposed, with the ending that the file always gets."""
    ending = Path(name).suffix
    dialog = wx.FileDialog(
        parent,
        question,
        defaultFile=name,
        wildcard=file_type(files, ending[1:]),
        style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
    )
    chosen = dialog.GetPath() if dialog.ShowModal() == wx.ID_OK else ""
    dialog.Destroy()
    if not chosen:
        return None
    return Path(chosen if chosen.lower().endswith(ending) else chosen + ending)
