from pathlib import Path

from PIL import Image

from gui import appicon


def test_the_icon_has_every_size_that_windows_shows() -> None:
    with Image.open(Path(appicon._FOLDER) / "AccessibleMangaReader.ico") as icon:
        assert icon.format == "ICO"
        sizes = {(size, size) for size in (16, 24, 32, 48, 64, 128, 256)}
        assert sizes <= set(icon.info["sizes"])
