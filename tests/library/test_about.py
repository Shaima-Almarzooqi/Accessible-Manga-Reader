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


def test_the_manual_opens_in_a_window(open_app: OpenApp, monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[tuple[str, str]] = []

    def view(_parent: Any, title: str, html: str, file_name: str) -> None:
        assert "<h1>" in html
        shown.append((title, file_name))

    monkeypatch.setattr(about, "show_html_view", view)
    choose(open_app(), "User manual")
    assert shown == [(f"{config.APP_NAME} - User Manual", "manual.html")]
