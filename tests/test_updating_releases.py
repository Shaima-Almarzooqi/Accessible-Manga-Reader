"""Which release on GitHub is newer than this copy."""

import re
from typing import Any

import pytest

from core import config, updating
from core.updating.releases import Asset, newest_release


def release(tag: str, **extra: Any) -> dict[str, Any]:
    page = f"https://example.invalid/{tag}"
    return {"tag_name": tag, "body": f"notes for {tag}", "html_url": page, **extra}


def version(*releases: dict[str, Any], current: str = "0.10.1", betas: bool = True) -> str | None:
    update = newest_release(list(releases), current, include_betas=betas)
    return update.version if update else None


def test_the_newest_is_offered_with_its_notes_and_downloads() -> None:
    file = {
        "name": "app.zip",
        "browser_download_url": "https://example.invalid/app",
        "size": 3,
        "digest": "sha256:abc",
    }
    releases = [release("v0.9.0"), release("v0.12.0", assets=[file]), release("v0.11.0")]
    update = newest_release(releases, "0.10.1")
    assert update
    assert (update.version, update.notes) == ("0.12.0", "notes for v0.12.0")
    assert update.url == "https://example.invalid/v0.12.0"
    assert update.assets == [Asset("app.zip", "https://example.invalid/app", 3, sha256="abc")]


def test_the_same_or_an_older_version_is_not_offered() -> None:
    assert version(release("v0.10.1"), release("v0.9.0")) is None


def test_versions_are_compared_as_numbers() -> None:
    assert version(release("v0.10.0"), current="0.9.0") == "0.10.0"
    assert version(release("v0.9.0"), current="0.10.0") is None


def test_betas_are_only_for_who_wants_them() -> None:
    releases = [release("v0.12.0", prerelease=True), release("v0.11.0")]
    assert version(*releases, betas=False) == "0.11.0"
    assert version(*releases, betas=True) == "0.12.0"


def test_a_draft_is_not_offered() -> None:
    assert version(release("v9.9.9", draft=True)) is None


@pytest.mark.parametrize(
    "answer",
    [None, {}, "nonsense", [None, 42], [{"tag_name": "not-a-version"}], [{"tag_name": ""}], [{}]],
)
def test_an_answer_of_another_shape_holds_no_update(answer: Any) -> None:
    assert newest_release(answer, "0.10.1") is None


def test_a_current_version_that_cannot_be_read_gets_no_update() -> None:
    assert version(release("v0.11.0"), current="garbage") is None


def test_the_addresses_are_those_of_one_project() -> None:
    """A build writes its own in data/project.txt: see .github/workflows/build.yml."""
    found = re.fullmatch(r"https://github\.com/([\w-]+/[\w-]+)", config.PROJECT_URL)
    assert found
    assert f"https://api.github.com/repos/{found[1]}/releases" == config.RELEASES_URL


def test_without_internet_the_app_hears_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    import requests

    def no_internet(*_args: Any, **_rest: Any) -> None:
        raise requests.ConnectionError("no route")

    monkeypatch.setattr(requests, "get", no_internet)
    assert updating.look_for_update("0.1.0") is None
