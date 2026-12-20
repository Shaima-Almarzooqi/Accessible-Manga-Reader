import pytest

from core.reading.batches import align_to_batch, make_batches


@pytest.mark.parametrize(
    ("pages", "size", "batches"),
    [
        ([1, 2, 3, 4, 5], 2, [[1, 2], [3, 4], [5]]),
        # Pages that are already read are a gap in the story.
        ([1, 2, 4, 5, 6, 8], 4, [[1, 2], [4, 5, 6], [8]]),
        ([3, 4, 7], 1, [[3], [4], [7]]),
        ([], 4, []),
    ],
)
def test_pages_go_together_only_when_they_follow_each_other(
    pages: list[int], size: int, batches: list[list[int]]
) -> None:
    assert make_batches(pages, size) == batches


@pytest.mark.parametrize(
    ("scripts", "batch", "aligned"),
    [
        ({3: "a", 4: "b"}, [3, 4], {3: "a", 4: "b"}),
        # Numbered from one, or with other numbers: the order decides.
        ({1: "a", 2: "b"}, [3, 4], {3: "a", 4: "b"}),
        ({1: "a"}, [2], {2: "a"}),
        ({12: "b", 11: "a"}, [5, 6], {5: "a", 6: "b"}),
        # A page is missing, and nothing says which.
        ({1: "a"}, [5, 6], {1: "a"}),
        ({}, [1, 2], {}),
    ],
)
def test_scripts_get_the_numbers_of_the_pages_that_were_sent(
    scripts: dict[int, str], batch: list[int], aligned: dict[int, str]
) -> None:
    assert align_to_batch(scripts, batch) == aligned
