"""Putting an update in the place of this copy, which keeps working until that is done."""

import subprocess
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.updating import Kind, apply, applying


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


def test_an_installed_copy_runs_the_installer_which_opens_the_app_again(started: list[Any]) -> None:
    apply(Kind.INSTALLED, Path("setup.exe"))
    assert started == [[Path("setup.exe"), "/SILENT", "/NORESTART", "/OPEN=yes"]]
    script = (Path(applying.__file__).parents[2] / "installer.iss").read_text(encoding="utf-8")
    assert "{param:OPEN|no}') = 'yes'" in script


def run_the_script(monkeypatch: pytest.MonkeyPatch, started_in: Path) -> None:
    """For real, but at once, and writing down that it starts the app again. Left to itself it
    stands where the app was started: in Explorer that is the folder of the app."""
    start = subprocess.Popen

    def popen(command: Any, cwd: Path = started_in, **rest: Any) -> None:
        start(command, cwd=cwd, **rest).wait(timeout=120)

    monkeypatch.setattr(subprocess, "Popen", popen)
    noted = applying._SWAP.replace('start ""', "echo>started")
    monkeypatch.setattr(applying, "_SWAP", noted)


@pytest.mark.parametrize("name", ["amr", "José & Zoë", "漫画", "100% amr"])
def test_a_folder_is_swapped_whatever_it_is_called_and_from_where_it_was_started(
    program: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    program = program.parent.rename(tmp_path / name) / "app.exe"
    downloads = tmp_path / "updates"
    downloads.mkdir()
    run_the_script(monkeypatch, started_in=program.parent)
    applying.swap_folder(update(downloads, app="new"), program)
    assert program.read_text() == "new"
    assert {path.name for path in tmp_path.iterdir()} == {name, "updates"}
    assert {path.name for path in downloads.iterdir()} == {"update.zip", "started"}


def test_it_waits_until_the_app_has_let_go_of_its_files(
    program: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a busy computer that takes longer than a few seconds."""
    run_the_script(monkeypatch, started_in=tmp_path)
    again = applying._SWAP.replace("goto :again", "(echo>missed & goto :again)")
    monkeypatch.setattr(applying, "_SWAP", again)
    held = program.open()

    def let_go() -> None:
        while not (tmp_path / "missed").exists():
            time.sleep(0.1)
        held.close()

    threading.Thread(target=let_go, daemon=True).start()
    applying.swap_folder(update(tmp_path, app="new"), program)
    assert held.closed
    assert program.read_text() == "new"


def test_when_the_new_copy_cannot_be_moved_the_old_one_is_put_back(
    program: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_the_script(monkeypatch, started_in=program.parent)
    broken = applying._SWAP.replace('move "%AMR_NEW%"', 'move "%AMR_NEW%.gone"')
    monkeypatch.setattr(applying, "_SWAP", broken)
    applying.swap_folder(update(tmp_path, app="new"), program)
    assert program.read_text() == "old"
    assert (tmp_path / "started").exists()


def test_an_empty_update_changes_nothing(started: list[Any], program: Path, tmp_path: Path) -> None:
    with pytest.raises(OSError, match="did not unpack"):
        applying.swap_folder(update(tmp_path), program)
    assert (program.read_text(), started) == ("old", [])
