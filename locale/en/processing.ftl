processing-progress-log = Progress &log:
processing-converted-pages = Con&verted pages:
processing-previous-page = &Previous page
processing-next-page = &Next page
processing-read-now = &Read now
processing-page =
    Page { $number } of { $page_count }
    { $script }
processing-converted-pages-none-yet = Con&verted pages: none yet
processing-converted-pages-showing-page =
    Con&verted pages: showing page { $showing }, { $position } of { $order } converted
processing-processing-percent = Processing { $title } - { $percent } percent
processing-not-converted-yet-choose =
    Not converted yet: { $missing ->
        [one] page
       *[other] pages
    } { $join }. Choose Process again to retry { $missing ->
        [one] it
       *[other] them
    }.
processing-cancelled-pages-were-saved =
    Cancelled. { $pages_done ->
        [one] { $pages_done } page was
       *[other] { $pages_done } pages were
    } saved and processing can be resumed at any time.
processing-finished-pages-processed =
    Finished. { $pages_done ->
        [one] { $pages_done } page
       *[other] { $pages_done } pages
    } processed.
processing-pages-failed-will-retried =
    { $pages_failed ->
        [one] { $pages_failed } page
       *[other] { $pages_failed } pages
    } failed and will be retried if you choose Process again.
processing-select-read-now-start =
    Select Read now to start reading, or Close to return to your library.
processing-cancelling-progress-so-far =
    Cancelling. Progress so far is saved; the request currently in flight will be discarded. You can close this window now.
processing-close-now = &Close now
processing-still-being-processed-stop =
    '{ $title }' is still being processed. Stop it and close this window? Pages already converted are saved, and you can carry on later with Process again.
processing-stop-processing = Stop processing
processing-window = Processing { $title }
