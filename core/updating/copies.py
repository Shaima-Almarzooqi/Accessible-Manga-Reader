"""Which kind of copy of the app this is, and so which download it needs."""

import os
import sys
from enum import Enum
from pathlib import Path

from core import config
from core.texts import tr

from .releases import Asset


class Kind(Enum):
    INSTALLED = "installed"  # by the installer, in Program Files; that does the work itself
    FOLDER = "folder"  # the zip, wherever the reader put it; swapped after the app has closed
    SINGLE = "single"  # one file that unpacks itself to run; it cannot replace itself
    SOURCE = "source"


def _install_folders() -> list[Path]:
    """A 32-bit installer on a 64-bit Windows puts the app in the other Program Files."""
    variables = ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")
    return [Path(os.environ[name]) / config.APP_NAME for name in variables if name in os.environ]


def kind_of(program: Path, parts: Path, install_folders: list[Path]) -> Kind:
    """The kind of a packaged copy: where the program is, and where it runs its parts from."""
    here = program.parent
    if any(here.is_relative_to(folder) for folder in install_folders):
        return Kind.INSTALLED
    # A single file unpacks its parts somewhere else, a folder has them beside the program.
    return Kind.FOLDER if parts.is_relative_to(here) else Kind.SINGLE


def kind_of_this_copy() -> Kind:
    if not getattr(sys, "frozen", False):
        return Kind.SOURCE
    parts = Path(getattr(sys, "_MEIPASS", sys.executable))
    return kind_of(Path(sys.executable), parts, _install_folders())


def architecture() -> str:
    """As it is in the names of the downloads."""
    arm = "ARM" in os.environ.get("PROCESSOR_ARCHITECTURE", "").upper()
    return "arm64" if arm else "x64"


def asset_for(assets: list[Asset], kind: Kind, arch: str = "") -> Asset | None:
    """The download for this kind of copy and this processor: another would not run."""
    if kind is Kind.SOURCE:
        return None
    ending = ".zip" if kind is Kind.FOLDER else ".exe"
    for asset in assets:
        name = asset.name.lower()
        is_installer = "setup" in name
        if (
            name.endswith(ending)
            and (arch or architecture()) in name
            and is_installer is (kind is Kind.INSTALLED)
        ):
            return asset
    return None


def why_not_here(kind: Kind, folder: Path | None = None) -> str:
    """Why this copy cannot be updated from here, or nothing when it can."""
    if kind is Kind.SOURCE:
        return tr("update-copy-running-from-source")
    if kind is Kind.SINGLE:
        return tr("update-single-file-version-cannot")
    # The installer asks Windows itself whether it may write.
    folder = folder or Path(sys.executable).parent
    if kind is Kind.FOLDER and not os.access(folder, os.W_OK):
        return tr("update-copy-folder-cannot-written")
    return ""
