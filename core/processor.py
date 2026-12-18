"""Batch processor.

Walks a book's unprocessed pages in batches, sends each batch to the API,
parses the returned scripts, updates the running character notes, and
saves the book after every batch so nothing is ever lost.

GUI-independent: progress is reported through callbacks, and the whole
run happens on whatever thread calls process_book() (the GUI runs it on
a worker thread and marshals callbacks with wx.CallAfter).
"""

import time

from . import api_client, capture, diagnostics, library, prompts, series


class ProcessResult:
    def __init__(self):
        self.pages_done = 0
        self.pages_failed = []
        self.cancelled = False
        self.error = ""


def character_bank_status(book, bank, reference_count=0, enabled=True):
    """A plain progress line saying what series information is in use."""
    series_name = (getattr(book, "series", "") or "").strip()
    if not bank:
        if series_name and not enabled:
            return (
                "Character bank: %s is assigned, but the bank is "
                "switched off for this book." % series_name
            )
        if series_name:
            return (
                "Character bank: %s is assigned, but it has no saved "
                "characters yet. The characters found on these pages "
                "are saved to it as the run goes on." % series_name
            )
        return (
            "Character bank: not used for this run. Assign the book to a "
            "series before processing to use one."
        )

    characters = len(bank.get("characters") or [])
    name = (bank.get("name") or series_name or "this series").strip()
    return (
        "Character bank: using %s with %d saved character%s and %d "
        "reference picture%s available for this run."
        % (
            name,
            characters,
            "" if characters == 1 else "s",
            reference_count,
            "" if reference_count == 1 else "s",
        )
    )


def make_batches(page_numbers, batch_size):
    """Split page numbers into consecutive-run batches of at most batch_size.

    Keeping batches consecutive matters: the model reads pages in story
    order, and gaps (already-processed pages) should not be bridged inside
    a single request.
    """
    batches = []
    current = []
    for number in page_numbers:
        if current and (len(current) >= batch_size or number != current[-1] + 1):
            batches.append(current)
            current = []
        current.append(number)
    if current:
        batches.append(current)
    return batches


def align_to_batch(scripts, batch):
    """Map a model's page numbering onto the pages we actually asked for.

    Models sometimes number their output from 1 ("=== PAGE 1 ===") no
    matter which pages were sent, so a batch of page 2 comes back
    labelled page 1 and would otherwise be discarded as unparseable.

    When the response contains exactly as many page blocks as the batch
    but the numbers do not match, the blocks are taken in order and
    assigned to the batch's pages: the images were sent in order and the
    model was told so, which makes position the reliable signal and the
    label the unreliable one.

    Anything else is returned untouched, so a genuinely partial response
    is still reported as partial rather than being silently misfiled.
    """
    if not scripts:
        return scripts
    if all(number in scripts for number in batch):
        return scripts
    if len(scripts) != len(batch):
        return scripts
    ordered = [scripts[key] for key in sorted(scripts)]
    return dict(zip(batch, ordered))


def process_book(book, settings, on_progress=None, cancel_check=None, pages=None):
    """Process pages of `book`.

    By default every unprocessed page is done. Pass `pages` (a list of
    1-based page numbers) to process an explicit set instead, which is
    how reprocessing a range works: the caller clears those pages'
    scripts first, then names them here.

    on_progress(message, done, total) is called with human-readable status.
    cancel_check() returning True stops after the current request.
    Returns a ProcessResult.
    """
    result = ProcessResult()
    if pages is None:
        pending = book.unprocessed_pages()
    else:
        # Trust the caller's order but keep only real, unprocessed pages,
        # so a stale range cannot resend work that is already done.
        pending = [n for n in pages if 1 <= n <= book.page_count and n not in book.scripts]
    total = len(pending)
    if not pending:
        return result

    # A partially processed book keeps the style of its existing pages,
    # even if the global preference changed. GUI callers offer a whole-book
    # conversion first; this core guard prevents mixed output for every
    # other caller too.
    settings = library.processing_settings(book, settings)
    script_style = settings["script_style"]

    comic_type = settings.get("comic_type") or settings.get("reading_direction", "manga")
    custom_prompt = ""
    custom_map = settings.get("custom_prompts")
    if isinstance(custom_map, dict):
        resolved = {"rtl": "manga", "ltr": "western", "vertical": "webtoon"}.get(
            comic_type, comic_type
        )
        custom_prompt = custom_map.get(resolved, "")
    system_prompt = prompts.build_system_prompt(
        comic_type,
        settings["verbosity"],
        settings["output_language"],
        custom_prompt=custom_prompt,
        script_style=script_style,
    )

    # Exhaustive scripts are long: scale the response budget with
    # verbosity and batch size so scripts are never cut off mid-page.
    per_page_tokens = {"concise": 700, "detailed": 1500, "extensive": 3200}.get(
        settings["verbosity"], 1500
    )
    batch_size = max(1, int(settings["pages_per_request"]))
    needed_tokens = per_page_tokens * batch_size + 1000
    client_settings = dict(settings)
    client_settings["max_tokens"] = max(int(settings.get("max_tokens", 8000)), needed_tokens)

    try:
        client = api_client.create_client(client_settings)
    except api_client.ApiError as error:
        result.error = str(error)
        return result
    except Exception as error:  # misconfiguration, unexpected failure
        result.error = "Could not start the AI client: %s" % error
        return result

    batches = make_batches(pending, max(1, int(settings["pages_per_request"])))
    delay = float(settings.get("request_delay_seconds", 0))

    # What the series knows is merged in at send time and never
    # written into the book. Folding it into book.character_notes
    # would make every character in the series look like one this
    # volume has met, and the pictures are ordered by exactly that.
    #
    # The bank is held open for the whole run rather than read once
    # before it. An empty bank used to be dropped here, which meant
    # the first volume of a series could never benefit from the
    # feature it was busy filling: the names arrive with the first
    # batch, so the pictures can be cut and sent from the second one.
    using_bank = bool(getattr(book, "series", "")) and getattr(book, "use_character_bank", True)
    bank = series.load_series(book.series) if using_bank else None

    def bank_in_use():
        """The bank, but only once it holds something worth sending."""
        return bank if (bank and bank.get("characters")) else None

    def notes_to_send():
        """The book's own notes, with the series bank behind them."""
        if not bank_in_use():
            return book.character_notes
        return series.notes_for_book(bank, book.character_notes)

    def references_now():
        """Pictures to send, the people this volume is about first."""
        if not bank_in_use():
            return []
        return series.pictures_for_prompt(bank, names=series.names_in_notes(book.character_notes))

    def previous_ending(first_page):
        """A short prose tail that lets story batches join naturally."""
        if script_style != "story" or first_page <= 1:
            return ""
        previous = book.scripts.get(first_page - 1, "")
        previous = prompts.strip_panel_labels(previous).strip()
        # Enough for the final beat and speaker without spending the next
        # request's context on a page the model must not rewrite.
        return previous[-1600:]

    def capture_pictures(batch, image_paths):
        """Ask where the characters are, and cut the crops out.

        A reader who cannot see the book cannot choose a reference
        picture, so the model is asked to point at each character and
        the app crops the page itself. Run again whenever the book has
        named somebody the bank has no picture of -- a character who
        first appears halfway through a volume would otherwise go
        without one until the next book. Each run costs one request,
        so it is skipped entirely while everybody already has a
        picture, and it is allowed to fail without touching the run.
        """
        missing = capture.characters_without_pictures(
            bank, series.names_in_notes(book.character_notes)
        )
        if not missing:
            return False
        if on_progress:
            on_progress(
                "Character bank: looking for pictures of %d character%s."
                % (len(missing), "" if len(missing) == 1 else "s"),
                result.pages_done,
                total,
            )
        text = "%s\n\nCHARACTER NOTES:\n%s" % (capture.PROMPT, notes_to_send())
        content = api_client.build_content(batch, image_paths, text)
        try:
            answer = client.request_scripts(
                "You look at comic pages and answer with JSON only.",
                content,
                cancel_check=cancel_check,
            )
            boxes = capture.parse_boxes(answer)
            if not boxes:
                if on_progress:
                    on_progress(
                        "Character bank: no new reference pictures were saved.",
                        result.pages_done,
                        total,
                    )
                return True
            saved = capture.store(bank, book, boxes, dict(zip(batch, image_paths)))
            if saved:
                series.save_series(bank)
                if on_progress:
                    on_progress(
                        "Character bank: saved %d new reference picture%s."
                        % (len(saved), "" if len(saved) == 1 else "s"),
                        result.pages_done,
                        total,
                    )
            elif on_progress:
                on_progress(
                    "Character bank: no new reference pictures were saved.",
                    result.pages_done,
                    total,
                )
        except Exception:
            # Reference pictures are a bonus. A book that processes
            # without them is still a finished book.
            if on_progress:
                on_progress(
                    "Character bank: no new reference pictures were saved. Processing continues.",
                    result.pages_done,
                    total,
                )
        return True

    def keep_late_answer(batch, scripts, notes):
        """Save an answer that arrived just after the reader cancelled.

        Read back from disk first: a newer run may have written these
        pages while this one was being cancelled, and its work is the
        one to keep. Anything still missing is this answer's to fill.
        """
        try:
            on_disk = library.Book.load(book.workspace)
            missing = [
                number
                for number in batch
                if number in scripts and not (on_disk.scripts.get(number) or "").strip()
            ]
            if not missing:
                return
            for number in missing:
                on_disk.scripts[number] = scripts[number]
                book.scripts[number] = scripts[number]
            if notes:
                on_disk.character_notes = series.notes_with_dropped_characters(
                    on_disk.character_notes, notes
                )
            on_disk.output_language = settings.get("output_language", "English")
            on_disk.script_style = script_style
            on_disk.save()
            result.pages_done += len(missing)
            diagnostics.write(
                "processing", "late answer kept", pages=",".join(str(n) for n in missing)
            )
            if on_progress:
                on_progress(
                    "Pages %s came back as you cancelled and were saved."
                    % ", ".join(str(number) for number in missing),
                    result.pages_done,
                    total,
                )
        except Exception as error:
            diagnostics.failure("processing", "late answer not kept", error)

    def remember_characters():
        """Fold what the book has learned into the series bank.

        The reader agreed to this when the run started, so there is
        nothing to ask here. A name the reader typed themselves is
        never overwritten; that is handled inside set_character.
        """
        if bank is None:
            return
        try:
            added = series.merge_notes(bank, book.character_notes)
            if added:
                series.save_series(bank)
                if on_progress:
                    on_progress(
                        "Character bank: added %d character%s to %s."
                        % (
                            len(added),
                            "" if len(added) == 1 else "s",
                            bank.get("name") or book.series,
                        ),
                        result.pages_done,
                        total,
                    )
        except Exception as error:
            diagnostics.failure("bank", "characters not saved", error)

    if hasattr(client, "on_key_switch") and on_progress:

        def announce_key_switch(new_index, key_total, reason):
            on_progress(
                "Switching to API key %d of %d. Previous key: %s" % (new_index, key_total, reason),
                result.pages_done,
                total,
            )

        client.on_key_switch = announce_key_switch

    if on_progress:
        on_progress(
            "Starting: %d pages to process in %d batches. Each batch is "
            "one AI request and typically takes 20 to 90 seconds, so "
            "quiet gaps between announcements are normal." % (total, len(batches)),
            0,
            total,
        )
        on_progress(
            character_bank_status(book, bank_in_use(), len(references_now()), enabled=using_bank),
            0,
            total,
        )

    def request_one_page(number):
        """Ask for a single page on its own, returning its script or None.

        Used to recover a page the model merged into a neighbour's
        section: sent alone, there is no other image to merge it with.
        """
        paths = [book.page_image_path(number)]
        text = prompts.build_user_text(
            [number],
            notes_to_send(),
            book.title,
            user_instructions=book.user_instructions,
            script_style=script_style,
            previous_ending=previous_ending(number),
        )
        content = api_client.build_content([number], paths, text, references=references_now())
        response = client.request_scripts(system_prompt, content, cancel_check=cancel_check)
        got, _ = prompts.parse_response(response, previous_notes=book.character_notes)
        return align_to_batch(got, [number]).get(number)

    for batch_index, batch in enumerate(batches):
        if cancel_check and cancel_check():
            result.cancelled = True
            return result

        if on_progress:
            on_progress(
                "Processing pages %d to %d (batch %d of %d)..."
                % (batch[0], batch[-1], batch_index + 1, len(batches)),
                result.pages_done,
                total,
            )

        image_paths = [book.page_image_path(n) for n in batch]
        started_at = time.time()
        diagnostics.write(
            "processing",
            "batch sent",
            book=book.title,
            pages="%d-%d" % (batch[0], batch[-1]),
            model=settings.get("%s_model" % settings.get("provider", ""), "?"),
            provider=settings.get("provider", "?"),
            script_style=script_style,
            pictures=len(references_now()),
            notes_characters=len(series.names_in_notes(notes_to_send())),
        )
        user_text = prompts.build_user_text(
            batch,
            notes_to_send(),
            book.title,
            user_instructions=book.user_instructions,
            script_style=script_style,
            previous_ending=previous_ending(batch[0]),
        )
        content = api_client.build_content(
            batch, image_paths, user_text, references=references_now()
        )

        try:
            response_text = client.request_scripts(
                system_prompt, content, cancel_check=cancel_check
            )
            scripts, notes = prompts.parse_response(
                response_text, previous_notes=book.character_notes
            )
            scripts = align_to_batch(scripts, batch)
            diagnostics.write(
                "processing",
                "batch answered",
                pages="%d-%d" % (batch[0], batch[-1]),
                seconds=time.time() - started_at,
                pages_returned=len(scripts),
                characters=len(response_text),
            )
        except api_client.ApiError as error:
            if "Cancelled" in str(error):
                result.cancelled = True
                return result
            diagnostics.failure(
                "processing",
                "batch failed",
                error,
                pages="%d-%d" % (batch[0], batch[-1]),
                seconds=time.time() - started_at,
            )
            result.error = str(error)
            result.pages_failed.extend(batch)
            return result
        except ValueError:
            # Unparseable response: skip this batch, keep going. These
            # pages stay unprocessed and a Resume pass will retry them.
            result.pages_failed.extend(batch)
            if on_progress:
                on_progress(
                    "Pages %d to %d could not be parsed; they will be "
                    "retried on Resume." % (batch[0], batch[-1]),
                    result.pages_done,
                    total,
                )
            continue
        except Exception as error:
            # Anything unforeseen (an unreadable page file, a library
            # fault): stop with a readable message rather than killing
            # the worker thread. Pages already saved are unaffected.
            result.error = "Unexpected error on pages %d to %d: %s" % (batch[0], batch[-1], error)
            result.pages_failed.extend(batch)
            return result

        if cancel_check and cancel_check():
            # Cancelled while this request was in flight. The pages
            # came back and were paid for, so they are kept rather
            # than thrown away -- but only where nothing has been
            # written since, so a cancelled run still cannot overwrite
            # a newer one's work.
            result.cancelled = True
            keep_late_answer(batch, scripts, notes)
            return result

        # Models sometimes describe two images under one page header,
        # which would silently lose the second page. Ask for anything
        # missing on its own rather than dropping it -- alone, there is
        # nothing for it to be merged with.
        missing = [n for n in batch if n not in scripts]
        if missing and len(batch) > 1:
            for number in missing:
                if cancel_check and cancel_check():
                    result.cancelled = True
                    return result
                if on_progress:
                    on_progress(
                        "Page %d came back combined with another page; "
                        "asking for it on its own." % number,
                        result.pages_done,
                        total,
                    )
                try:
                    recovered = request_one_page(number)
                except Exception:
                    recovered = None  # leave it for a later Process again
                if recovered:
                    scripts[number] = recovered

        for number in batch:
            if number in scripts:
                book.scripts[number] = scripts[number]
                result.pages_done += 1
            else:
                result.pages_failed.append(number)
        # Record what the pages were actually produced in, so an
        # export can label the book correctly later even if the
        # setting has changed.
        book.output_language = settings.get("output_language", "English")
        book.script_style = script_style
        if notes:
            book.character_notes = series.notes_with_dropped_characters(book.character_notes, notes)
        if bank is not None:
            # The names this batch learned join the series before the
            # next request is built, so the rest of the book is read
            # with them -- and with any picture cut from these pages.
            remember_characters()
            capture_pictures(batch, image_paths)
        book.save()  # crash-safe checkpoint after every batch

        if on_progress:
            percent = int(round(100.0 * result.pages_done / total))
            on_progress(
                "Saved pages %d to %d. %d of %d pages done, %d percent."
                % (batch[0], batch[-1], result.pages_done, total, percent),
                result.pages_done,
                total,
            )

        is_last = batch_index == len(batches) - 1
        if delay > 0 and not is_last:
            waited = 0.0
            while waited < delay:
                if cancel_check and cancel_check():
                    result.cancelled = True
                    return result
                time.sleep(min(1.0, delay - waited))
                waited += 1.0

    return result
