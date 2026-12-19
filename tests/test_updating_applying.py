"""Putting an update in the place of this copy, which keeps working until that is done."""

import subprocess
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.updating import Kind, apply
from core.updating.applying import swap_folder, swap_script


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    commands: list[Any] = []
    monkeypatch.setattr(subprocess, "Popen", lambda command, **_rest: commands.append(command))
    return commands


@pytest.fixture
def program(tmp_path: Path) -> Path:
    path = tmp_path / "amr" / "app.exe"
    path.parent.mkdir()
    path.write_text("old")
    return path


def update(tmp_path: Path, **files: str) -> Path:
    path = tmp_path / "update.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(f"{name}.exe", content)
    return path


def test_an_installed_copy_runs_the_installer(started: list[Any]) -> None:
    apply(Kind.INSTALLED, Path("setup.exe"))
    assert started == [[Path("setup.exe"), "/SILENT", "/NORESTART"]]


def test_a_folder_is_unpacked_beside_this_one_and_swapped_by_a_script(
    started: list[Any], program: Path, tmp_path: Path
) -> None:
    swap_folder(update(tmp_path, app="new"), program)
    assert program.read_text() == "old"
    assert (tmp_path / "amr.new" / "app.exe").read_text() == "new"
    script = tmp_path / "finish-update.bat"
    assert started == [["cmd", "/c", script]]
    assert b"\r\n" in script.read_bytes() and b"\r\r" not in script.read_bytes()


def test_an_empty_update_changes_nothing(started: list[Any], program: Path, tmp_path: Path) -> None:
    with pytest.raises(OSError, match="did not unpack"):
        swap_folder(update(tmp_path), program)
    assert (program.read_text(), started) == ("old", [])


def test_the_old_copy_stays_until_the_new_one_is_there() -> None:
    folder = Path("C:/amr")
    script = swap_script(folder, Path("C:/amr.new"), folder / "app.exe", Path("C:/amr.old"))
    steps = [
        "ping",  # Windows holds the files of a program that runs
        'move "C:\\amr" "C:\\amr.old"',
        'move "C:\\amr.new" "C:\\amr"',
        'start "" "C:\\amr\\app.exe"',
        ":restore",
        'move "C:\\amr.old" "C:\\amr"',
        'start "" "C:\\amr\\app.exe"',
        'del "%~f0"',
    ]
    places: list[int] = []
    for step in steps:
        places.append(script.index(step, places[-1] if places else 0))
    assert places == sorted(places)
