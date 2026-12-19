"""Which book is being read, and what has to wait for it."""

from pathlib import Path

import pytest

from core.jobs import JobRegistry
from core.library import Book


@pytest.fixture
def registry() -> JobRegistry:
    return JobRegistry()


@pytest.fixture
def first(tmp_path: Path) -> Book:
    return Book(tmp_path / "1", title="First", series="Riverside Diary")


@pytest.fixture
def second(tmp_path: Path) -> Book:
    return Book(tmp_path / "2", title="Second", series="Harbour Lights")


def test_while_nothing_is_read_nothing_has_to_wait(registry: JobRegistry, first: Book) -> None:
    assert registry.busy_reason() is None
    assert registry.blocked_reason(first) is None
    assert registry.series_reason("Riverside Diary") is None
    assert registry.current_title() == ""


def test_one_book_is_read_at_a_time(registry: JobRegistry, first: Book, second: Book) -> None:
    assert registry.start(first)
    assert not registry.start(second)
    assert not registry.start(first)
    assert "'First' is still being processed" in str(registry.busy_reason())
    assert registry.finish(first)
    assert registry.start(second)


def test_a_book_that_is_read_must_not_change_and_others_may(
    registry: JobRegistry, first: Book, second: Book
) -> None:
    registry.start(first)
    assert (registry.is_processing(first), registry.is_processing(second)) == (True, False)
    assert "First" in str(registry.blocked_reason(first))
    assert registry.blocked_reason(second) is None
    assert registry.blocked_reason(None) is None


def test_nor_may_the_people_of_its_series(registry: JobRegistry, first: Book) -> None:
    registry.start(first)
    assert "First" in str(registry.series_reason("riverside diary"))
    assert registry.series_reason("Harbour Lights") is None


def test_a_late_end_does_not_end_the_next_run(
    registry: JobRegistry, first: Book, second: Book
) -> None:
    registry.start(first)
    registry.finish(first)
    registry.start(second)
    assert not registry.finish(first)
    assert registry.is_processing(second)
    assert registry.finish()
    assert registry.busy_reason() is None
