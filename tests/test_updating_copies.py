"""Which kind of copy this is, and which download it needs."""

from pathlib import Path

import pytest

from core.updating import Asset, Kind, asset_for, kind_of_this_copy, why_not_here
from core.updating.copies import kind_of

PROGRAM_FILES = Path("C:/Program Files/Accessible Manga Reader")
NAMES = [
    f"AccessibleMangaReader-{arch}{ending}"
    for arch in ("x64", "arm64")
    for ending in ("-setup.exe", ".exe", ".zip")
]
ASSETS = [Asset(name, "https://example.com", 1) for name in NAMES]


@pytest.mark.parametrize(
    ("program", "parts", "kind"),
    [
        (PROGRAM_FILES / "app.exe", PROGRAM_FILES / "_internal", Kind.INSTALLED),
        (Path("D:/amr/app.exe"), Path("D:/amr/_internal"), Kind.FOLDER),
        (Path("D:/amr/app.exe"), Path("C:/Temp/_MEI123"), Kind.SINGLE),
    ],
)
def test_a_copy_is_known_by_where_its_parts_are(program: Path, parts: Path, kind: Kind) -> None:
    assert kind_of(program, parts, [PROGRAM_FILES]) is kind


def test_the_source_code_is_no_packaged_copy() -> None:
    assert kind_of_this_copy() is Kind.SOURCE


@pytest.mark.parametrize(
    ("kind", "arch", "name"),
    [
        (Kind.INSTALLED, "x64", "AccessibleMangaReader-x64-setup.exe"),
        (Kind.SINGLE, "x64", "AccessibleMangaReader-x64.exe"),
        (Kind.FOLDER, "x64", "AccessibleMangaReader-x64.zip"),
        (Kind.INSTALLED, "arm64", "AccessibleMangaReader-arm64-setup.exe"),
        (Kind.SINGLE, "arm64", "AccessibleMangaReader-arm64.exe"),
        (Kind.FOLDER, "arm64", "AccessibleMangaReader-arm64.zip"),
    ],
)
def test_a_copy_gets_the_download_of_its_kind_and_processor(
    kind: Kind, arch: str, name: str
) -> None:
    asset = asset_for(ASSETS, kind, arch)
    assert asset and asset.name == name


def test_without_a_fitting_download_there_is_none() -> None:
    assert asset_for(ASSETS[:3], Kind.FOLDER, "arm64") is None
    assert asset_for(ASSETS, Kind.SOURCE, "x64") is None


def test_a_copy_that_cannot_update_itself_says_why(tmp_path: Path) -> None:
    assert "cannot replace itself" in why_not_here(Kind.SINGLE)
    assert "git" in why_not_here(Kind.SOURCE)
    assert "cannot be written to" in why_not_here(Kind.FOLDER, tmp_path / "not there")
    assert why_not_here(Kind.FOLDER, tmp_path) == why_not_here(Kind.INSTALLED) == ""
