"""One run over a book: a batch of pages to the model, its scripts into the book, and on.

The book is saved after every batch, so whatever happens, what was read stays.
It runs on the thread that calls it and tells what it does through on_progress.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from PIL import Image

from core import diagnostics, library, prompts, series
from core.cutting import is_a_strip
from core.services import catalog, connect
from core.services.content import build_content
from core.services.errors import ApiError, CancelledError
from core.texts import tr

from . import checking, spending
from .bank import Bank
from .batches import align_to_batch, make_batches

# Called with a sentence for the reader, the pages done so far, and the pages to do.
OnProgress = Callable[[str, int, int], None]

# What a script of one page may need, so that a batch is never cut off halfway.
_TOKENS_PER_PAGE = {"concise": 700, "detailed": 1500, "extensive": 3200}
_TOKENS_FOR_NOTES = 1000

# How much of the last page goes along, so that a story reads on and a model knows who is
# there. Enough for the final moment and who spoke, and no more than that to pay for.
_ENDING = 1600


@dataclass
class ProcessResult:
    pages_done: int = 0
    pages_failed: list[int] = field(default_factory=list)
    cancelled: bool = False
    error: str = ""


def process_book(
    book: library.Book,
    settings: Mapping[str, Any],
    on_progress: OnProgress | None = None,
    cancel_check: Callable[[], bool] | None = None,
    pages: Sequence[int] | None = None,
) -> ProcessResult:
    """Read the pages of a book that have no script yet, or only those named in pages.

    To read pages again, the caller takes away their scripts first.
    """
    unread = book.unprocessed_pages()
    chosen = unread if pages is None else [page for page in pages if page in unread]
    if not chosen:
        return ProcessResult()
    run = _Run(book, settings, chosen, on_progress, cancel_check)
    run.read()
    return run.result


class _Run:
    def __init__(
        self,
        book: library.Book,
        settings: Mapping[str, Any],
        pages: Sequence[int],
        on_progress: OnProgress | None,
        cancel_check: Callable[[], bool] | None,
    ) -> None:
        self.book = book
        # A book that is partly read keeps its style, whatever the settings say.
        self.settings = {**settings, "script_style": book.style or settings["script_style"]}
        self.style: str = self.settings["script_style"]
        provider = self.settings["provider"]
        self.model: str = self.settings[f"{provider}_model"]
        self.cut = catalog.takes_pictures(provider, self.model)
        self.checks = (
            self.style == "story"
            and self.settings["check_stories"]
            and catalog.can_check(provider, self.model)
        )
        self.batches = make_batches(pages, self._pages_in_a_request(pages))
        self.total = len(pages)
        self.on_progress = on_progress
        self.cancel_check = cancel_check
        self.result = ProcessResult()
        self.bank = Bank(book)
        comic_type = self.settings["comic_type"]
        self.system_prompt = prompts.build_system_prompt(
            comic_type,
            self.settings["verbosity"],
            self.settings["output_language"],
            custom_prompt=self.settings["custom_prompts"].get(comic_type, ""),
            script_style=self.style,
        )

    def _pages_in_a_request(self, pages: Sequence[int]) -> int:
        """A strip is as much as a service takes that takes few images."""
        wanted = max(1, int(self.settings["pages_per_request"]))
        if self.cut or not pages:
            return wanted
        try:
            with Image.open(self.book.page_image_path(pages[0])) as page:
                return 1 if is_a_strip(page) else wanted
        except OSError:
            return wanted  # the first request tells what is wrong with it

    def read(self) -> None:
        try:
            self.client = connect.create_client(self._settings_for_client())
        except ApiError as error:
            self.result.error = str(error)
            return
        self.client.on_key_switch = self._announce_key
        self._say(
            tr(
                "reading-starting-pages-process-batches",
                total=self.total,
                batches=len(self.batches),
            )
        )
        self._say(self.bank.status())
        try:
            for index, batch in enumerate(self.batches):
                if index:
                    self._pause()
                self._stop_if_cancelled()
                self._say(
                    tr(
                        "reading-processing-pages-batch",
                        first=batch[0],
                        last=batch[-1],
                        index=index + 1,
                        batches=len(self.batches),
                    )
                )
                self._read_batch(batch)
                if self.result.error:
                    break
                if self.checks:
                    self._check_story(batch)
        except CancelledError:
            self.result.cancelled = True
        if tokens := spending.told(self.client.used):
            self._say(tokens)

    def _settings_for_client(self) -> dict[str, Any]:
        most_pages = max(1, int(self.settings["pages_per_request"]))
        needed = _TOKENS_PER_PAGE[self.settings["verbosity"]] * most_pages + _TOKENS_FOR_NOTES
        return {**self.settings, "max_tokens": max(int(self.settings["max_tokens"]), needed)}

    # One batch.

    def _read_batch(self, batch: list[int]) -> None:
        try:
            scripts, notes = self._ask(batch)
        except CancelledError:
            raise
        except prompts.NoScriptError as error:
            # They stay unread, so the next run takes them along.
            diagnostics.write(
                "processing", "no script in answer", pages=_span(batch), answer=error.answer
            )
            self.result.pages_failed += batch
            self._say(
                tr("reading-pages-did-not-come", first=batch[0], last=batch[-1], start=error.start)
            )
            return
        except Exception as error:  # noqa: BLE001 the result has to say what was read before this
            diagnostics.failure("processing", "batch failed", error, pages=_span(batch))
            self.result.pages_failed += batch
            self.result.error = (
                str(error)
                if isinstance(error, ApiError)
                else tr(
                    "reading-unexpected-error-on-pages", first=batch[0], last=batch[-1], error=error
                )
            )
            return
        if self._cancelled():
            self._keep_late_answer(batch, scripts, notes)
            raise CancelledError
        self._store(batch, scripts, notes)
        self._ask_again_for_missing(batch)
        self.result.pages_failed += [page for page in batch if page not in self.book.scripts]
        self._learn_people(batch)
        percent = round(100 * self.result.pages_done / self.total)
        self._say(
            tr(
                "reading-saved-pages-pages-done",
                first=batch[0],
                last=batch[-1],
                pages_done=self.result.pages_done,
                total=self.total,
                percent=percent,
            )
        )

    def _ask(self, pages: list[int]) -> tuple[dict[int, str], str]:
        """The script of each page, and the character notes. NoScriptError: no scripts in it."""
        notes, references = self.bank.notes(), self.bank.references(pages[0])
        text = prompts.build_user_text(
            pages,
            notes,
            self.book.title,
            user_instructions=self.book.user_instructions,
            script_style=self.style,
            previous_ending=self._ending_before(pages[0]),
        )
        started = time.time()
        diagnostics.write(
            "processing",
            "batch sent",
            book=self.book.title,
            pages=_span(pages),
            model=self.model,
            provider=self.settings["provider"],
            script_style=self.style,
            pictures=len(references),
            notes_characters=len(series.names_in_notes(notes)),
        )
        content = build_content(
            pages,
            self._images(pages).values(),
            text,
            references,
            cut=self.cut,
        )
        answer = self.client.request_scripts(self.system_prompt, content, self.cancel_check)
        scripts, new_notes = prompts.parse_response(answer, self.book.character_notes)
        diagnostics.write(
            "processing",
            "batch answered",
            pages=_span(pages),
            seconds=time.time() - started,
            pages_returned=len(scripts),
            characters=len(answer),
        )
        return align_to_batch(scripts, pages), new_notes

    def _images(self, pages: Sequence[int]) -> dict[int, str]:
        return {page: self.book.page_image_path(page) for page in pages}

    def _ending_before(self, page: int) -> str:
        """Of a script from the beginning of a line. A story has none of its marks."""
        before = max((each for each in self.book.wanted_pages if each < page), default=0)
        previous = self.book.scripts.get(before, "").strip()
        if self.style == "story":
            return prompts.strip_panel_labels(previous).strip()[-_ENDING:]
        start = len(previous) - _ENDING
        return previous[previous.find("\n", start) + 1 :] if start > 0 else previous

    def _ask_again_for_missing(self, batch: list[int]) -> None:
        """Models sometimes put two pages under one header. Sent alone, a page cannot be merged."""
        if len(batch) == 1:
            return
        for page in batch:
            if page in self.book.scripts:
                continue
            self._stop_if_cancelled()
            self._say(tr("reading-page-came-back-combined", page=page))
            try:
                alone, _notes = self._ask([page])
            except (ApiError, prompts.NoScriptError, OSError) as error:
                diagnostics.failure("processing", "page still missing", error, pages=page)
            else:
                self._store([page], alone, notes="")

    def _store(self, pages: list[int], scripts: dict[int, str], notes: str) -> None:
        """Into the book and onto the disk at once. They are paid for, whatever comes next."""
        for page in pages:
            if page in scripts:
                self.book.store(page, scripts[page])
                self.result.pages_done += 1
        _describe(self.book, self.settings, notes)
        self.book.save()

    def _keep_late_answer(self, batch: list[int], scripts: dict[int, str], notes: str) -> None:
        """Save pages that came back after the reader stopped: they are paid for. Only where
        nothing is written, because a newer run may have been there since."""
        late = [page for page in batch if page in scripts and page not in self.book.scripts]
        if not late:
            return
        for page in late:
            self.book.store(page, scripts[page])
        _describe(self.book, self.settings, notes)
        try:
            self.book.save()
        except OSError as error:
            diagnostics.failure("processing", "late answer not kept", error)
            return
        self.result.pages_done += len(late)
        pages = ", ".join(map(str, late))
        diagnostics.write("processing", "late answer kept", pages=pages)
        self._say(tr("reading-pages-came-back-as", pages=pages))

    # The look at the whole afterwards. A bonus: the story is there without it.

    def _check_story(self, batch: list[int]) -> None:
        for part in checking.finished_parts(self.book, batch):
            self._pause()
            self._stop_if_cancelled()
            self._say(tr("reading-checking-story", first=part[0], last=part[-1]))
            role, request = prompts.build_check_request(checking.text_of(self.book, part))
            images = self._images(part)
            try:
                content = build_content(images, images.values(), request, cut=self.cut)
                answer = self.client.request_scripts(role, content, self.cancel_check)
                self._stop_if_cancelled()
                corrected = checking.correct(self.book, part, answer)
                self.book.save()
            except CancelledError:
                raise
            except (ApiError, OSError) as error:
                diagnostics.failure("processing", "story not checked", error, pages=_span(part))
                self._say(tr("reading-story-not-checked", error=error))
                return
            if corrected:
                self._say(tr("reading-story-corrected", places=corrected))
            else:
                self._say(tr("reading-story-nothing-to-correct"))

    # The people of the series. A bonus as well.

    def _learn_people(self, batch: list[int]) -> None:
        """Before the next request, so the rest of the book is read with what this one taught."""
        if not self.bank.in_use:
            return
        try:
            added = self.bank.learn()
        except OSError as error:
            diagnostics.failure("bank", "characters not saved", error)
        else:
            if added:
                self._say(tr("reading-character-bank-added", added=len(added), name=self.bank.name))
        # Asked as long as somebody has none: people also turn up halfway a book.
        if missing := self.bank.without_picture():
            self._say(tr("reading-character-bank-looking-pictures", missing=len(missing)))
            self._take_pictures(batch)

    def _take_pictures(self, batch: list[int]) -> None:
        images = self._images(batch)
        role, question = prompts.build_picture_request(self.bank.notes())
        try:
            answer = self.client.request_scripts(
                role,
                build_content(images, images.values(), question),
                self.cancel_check,
            )
            # After that the reader can have the bank open, and this one is older.
            self._stop_if_cancelled()
            added = self.bank.add_pictures(answer, images)
        except CancelledError:
            raise
        except (ApiError, OSError) as error:
            diagnostics.failure("bank", "no pictures", error)
            self._say(tr("reading-character-bank-no-new"))
            return
        if added:
            self._say(tr("reading-character-bank-saved-new", added=len(added)))
        else:
            self._say(tr("reading-character-bank-no-new-reference"))

    # Talking to the reader, and listening.

    def _say(self, message: str) -> None:
        if self.on_progress:
            self.on_progress(message, self.result.pages_done, self.total)

    def _announce_key(self, number: int, total: int, reason: str) -> None:
        self._say(
            tr("reading-switching-api-key-previous", number=number, total=total, reason=reason)
        )

    def _cancelled(self) -> bool:
        return bool(self.cancel_check and self.cancel_check())

    def _stop_if_cancelled(self) -> None:
        if self._cancelled():
            raise CancelledError

    def _pause(self) -> None:
        """What the reader set between requests, to stay under a service's limit per minute."""
        left = float(self.settings["request_delay_seconds"])
        while left > 0:
            self._stop_if_cancelled()
            time.sleep(min(1.0, left))
            left -= 1.0


def _describe(book: library.Book, settings: Mapping[str, Any], notes: str) -> None:
    """Note what the scripts in a book were made with; the settings may change later."""
    book.output_language = settings["output_language"]
    book.script_style = settings["script_style"]
    book.character_notes = series.notes_with_dropped_characters(book.character_notes, notes)


def _span(pages: Sequence[int]) -> str:
    return f"{pages[0]}-{pages[-1]}"
