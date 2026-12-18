"""Which pages go in one request, and which script in the answer is for which page."""

from collections.abc import Iterable, Sequence


def make_batches(pages: Iterable[int], size: int) -> list[list[int]]:
    """Runs of consecutive pages, so a request never jumps over a part of the story."""
    batches: list[list[int]] = []
    for page in pages:
        if batches and len(batches[-1]) < size and page == batches[-1][-1] + 1:
            batches[-1].append(page)
        else:
            batches.append([page])
    return batches


def align_to_batch(scripts: dict[int, str], batch: Sequence[int]) -> dict[int, str]:
    """The scripts under the pages that were asked for.

    Models sometimes number from 1 whatever they were sent. With a script for every
    page the order says which is which. With fewer there is no telling, so those
    stay as they are and the missing pages are asked for again.
    """
    if len(scripts) != len(batch):
        return scripts
    return dict(zip(batch, (scripts[number] for number in sorted(scripts)), strict=True))
