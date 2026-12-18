import json
from pathlib import Path

import pytest

import self_test


def test_the_report_says_what_works_and_what_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> str:
        raise ImportError("no such library")

    monkeypatch.setattr(self_test, "CHECKS", {"broken": broken, "fine": lambda: "3 bytes"})
    assert self_test.run(tmp_path / "report.json") == 1
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["fine"] == "ok: 3 bytes"
    assert report["broken"].startswith("FAILED")
    assert "no such library" in report["broken"]


def test_the_main_window_can_be_loaded(app_data: Path) -> None:
    assert "gui.main_frame" in self_test.CHECKS["start"]()
