reprocess-choose-which-pages-send =
    Choose which pages of '{ $title }' to send to the AI again. It has { $page_count ->
        [one] { $page_count } page
       *[other] { $page_count } pages
    }.
reprocess-page-page = &This page (page { $current_page })
reprocess-pages-reprocess = Pages to reprocess
reprocess-pages-you-choose-replaced =
    The pages you choose are replaced; the rest of the book is left alone.
reprocess-reprocess = Re&process
reprocess-reprocess-whole-book-replaces =
    Reprocess the whole book? This replaces { $processed_count ->
        [one] the one processed page
       *[other] all { $processed_count } processed pages
    }.
reprocess-reprocess-whole-book = Reprocess the whole book
reprocess-needs-images =
    '{ $title }' has no stored page images (they were removed to free space), so it cannot be processed again. Import the original file again to get them back. What was read stays.
reprocess-not-read-yet =
    Those pages have not been processed yet, so there is nothing to replace. Use Process in the library to work through the pages that are still waiting.
