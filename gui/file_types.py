"""Which files a file window shows, in the notation of wxWidgets."""

from core.texts import tr


def file_type(label: str, *endings: str) -> str:
    """Such as "Images (*.jpg;*.png)|*.jpg;*.png". Put | between several."""
    patterns = ";".join(f"*.{ending}" for ending in endings)
    return f"{label} ({patterns})|{patterns}"


ALL_FILES = file_type(tr("common-all-files"), "*")
COMICS = file_type(tr("common-comics"), "cbz", "zip", "pdf") + "|" + ALL_FILES
IMAGES = (
    file_type(tr("common-images"), "jpg", "jpeg", "png", "webp", "bmp", "gif") + "|" + ALL_FILES
)
