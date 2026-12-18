"""What a series knows about its people, while one of its books is read."""

from collections.abc import Mapping

from core import series
from core.library import Book

from . import pictures


class Bank:
    """The saved characters of a book's series; nobody, for a book that uses none.

    It stays open for the whole run. Names come with the first answer, so already
    in the first volume of a series their pictures go along from the second.

    What the bank knows is added to a request and never to the book's own notes:
    there it would turn everybody in the series into somebody this volume has met.
    """

    def __init__(self, book: Book) -> None:
        self.book = book
        self.in_use = bool(book.series.strip()) and book.use_character_bank
        self.record = series.load_series(book.series) if self.in_use else series.blank_series("")

    @property
    def name(self) -> str:
        return self.record["name"]

    def notes(self) -> str:
        """The book's own notes, with what only the series knows behind them."""
        if not self.record["characters"]:
            return self.book.character_notes
        return series.notes_for_book(self.record, self.book.character_notes)

    def references(self, page: int) -> list[tuple[str, str, str]]:
        """The pictures to send with a page.

        There may be more people than pictures we can send. Whoever was on the pages
        just before is the likeliest to be on this one, then whoever this book has met.
        """
        if not self.record["characters"]:
            return []
        met = series.names_in_notes(self.book.character_notes)
        return series.pictures_for_prompt(self.record, [*self._last_seen(page), *met])

    def _last_seen(self, page: int) -> list[str]:
        """Who is named in the scripts before a page, the last one seen first."""
        last: dict[str, int] = {}
        for number, script in sorted(self.book.scripts.items()):
            if number < page:
                people = (character["name"] for character in self.record["characters"])
                last |= {name: number for name in people if name in script}
        return sorted(last, key=lambda name: -last[name])

    def learn(self) -> list[str]:
        """Take over who the book has met. Returns the names that are new to the series."""
        added = series.merge_notes(self.record, self.book.character_notes)
        if added:
            series.save_series(self.record)
        return added

    def without_picture(self) -> list[str]:
        """Who this book has met and we have no picture of."""
        met = series.names_in_notes(self.book.character_notes)
        return pictures.people_without_one(self.record, met)

    def add_pictures(self, answer: str, pages: Mapping[int, str]) -> list[str]:
        """Cut out whoever the model pointed at. Returns the names of who got a picture."""
        sightings = pictures.read_sightings(answer)
        added = pictures.add_pictures(self.record, self.book.title, sightings, pages)
        if added:
            series.save_series(self.record)
        return added

    def status(self) -> str:
        """What the reader hears about it at the start of a run."""
        if not self.book.series.strip():
            return (
                "Character bank: not used for this run. Assign the book to a series before "
                "processing to use one."
            )
        if not self.in_use:
            return (
                f"Character bank: {self.book.series} is assigned, but the bank is switched off "
                "for this book."
            )
        if not self.record["characters"]:
            return (
                f"Character bank: {self.book.series} is assigned, but it has no saved characters "
                "yet. The characters found on these pages are saved to it as the run goes on."
            )
        characters, references = len(self.record["characters"]), len(self.references(page=1))
        return (
            f"Character bank: using {self.name} with {characters} saved "
            f"character{'' if characters == 1 else 's'} and {references} reference "
            f"picture{'' if references == 1 else 's'} available for this run."
        )
