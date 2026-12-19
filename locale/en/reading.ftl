reading-character-bank-not-used =
    Character bank: not used for this run. Assign the book to a series before processing to use one.
reading-character-bank-assigned-but =
    Character bank: { $series } is assigned, but the bank is switched off for this book.
reading-character-bank-assigned-but-has =
    Character bank: { $series } is assigned, but it has no saved characters yet. The characters found on these pages are saved to it as the run goes on.
reading-character-bank-using-with =
    Character bank: using { $name } with { $characters } saved { $characters ->
        [one] character
       *[other] characters
    } and { $references } reference { $references ->
        [one] picture
       *[other] pictures
    } available for this run.
reading-starting-pages-process-batches =
    Starting: { $total ->
        [one] { $total } page
       *[other] { $total } pages
    } to process in { $batches ->
        [one] { $batches } batch
       *[other] { $batches } batches
    }. Each batch is one AI request and typically takes 20 to 90 seconds, so quiet gaps between announcements are normal.
reading-processing-pages-batch =
    Processing pages { $first } to { $last } (batch { $index } of { $batches })...
reading-pages-did-not-come =
    Pages { $first } to { $last } did not come back as a script. They are tried again the next time you process this book. The model said: { $start }
reading-unexpected-error-on-pages = Unexpected error on pages { $first } to { $last }: { $error }
reading-saved-pages-pages-done =
    Saved pages { $first } to { $last }. { $pages_done } of { $total } pages done, { $percent } percent.
reading-page-came-back-combined =
    Page { $page } came back combined with another page; asking for it on its own.
reading-pages-came-back-as = Pages { $pages } came back as you cancelled and were saved.
reading-character-bank-added =
    Character bank: added { $added } { $added ->
        [one] character
       *[other] characters
    } to { $name }.
reading-character-bank-looking-pictures =
    Character bank: looking for pictures of { $missing } { $missing ->
        [one] character
       *[other] characters
    }.
reading-character-bank-no-new =
    Character bank: no new reference pictures were saved. Processing continues.
reading-character-bank-saved-new =
    Character bank: saved { $added } new reference { $added ->
        [one] picture
       *[other] pictures
    }.
reading-character-bank-no-new-reference = Character bank: no new reference pictures were saved.
reading-switching-api-key-previous =
    Switching to API key { $number } of { $total }. Previous key: { $reason }
reading-page = { $book_title }, page { $page }
reading-checking-story =
    Checking the story of pages { $first } to { $last } beside all the pictures. This can take a few minutes.
reading-story-corrected =
    The story is checked, and corrected in { $places } { $places ->
        [one] place
       *[other] places
    }.
reading-story-nothing-to-correct = The story is checked. There was nothing to correct.
reading-story-not-checked = The story could not be checked, and stays as it was told. { $error }
reading-check-unreadable = The model's answer could not be read.
reading-tokens = The model read { $read } tokens and wrote { $written }. The website of your service says what those cost.
