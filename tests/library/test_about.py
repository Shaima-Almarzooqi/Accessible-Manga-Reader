from typing import Any

import pytest

from core import config
from gui.library import about
from tests.conftest import Questions, choose

from .conftest import OpenApp


def test_help_opens_the_right_pages(
    open_app: OpenApp, questions: Questions, pages_on_the_web: list[str]
) -> None:
    frame = open_app()
    choose(frame, "Visit project page on GitHub")
    choose(frame, "Report a problem")
    assert pages_on_the_web[0].startswith("https://github.com/")
    assert pages_on_the_web[1] == pages_on_the_web[0] + "/issues"
    choose(frame, f"About {config.APP_NAME}")
    assert f"Version {config.APP_VERSION}" in questions.asked[0]


def test_the_manual_opens_in_the_browser_when_there_is_no_view_for_it(
    open_app: OpenApp,
    questions: Questions,
    pages_on_the_web: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shown: list[str] = []
    works = iter([True, False])

    def view(_parent: Any, title: str, _html: str, _name: str) -> bool:
        shown.append(title)
        return next(works)

    monkeypatch.setattr(about, "show_html_view", view)
    frame = open_app()
    choose(frame, "User manual")
    assert (shown, pages_on_the_web) == ([f"{config.APP_NAME} - User Manual"], [])
    choose(frame, "User manual")
    assert pages_on_the_web[0].startswith("file:///")
    assert "<h1>" in (config.data_dir() / "manual.html").read_text(encoding="utf-8")
    assert "opened in your web browser instead" in questions.asked[0]
