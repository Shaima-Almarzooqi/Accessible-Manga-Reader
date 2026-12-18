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
reprocess-only-has-pages-so =
    '{ $title }' only has { $page_count ->
        [one] { $page_count } page
       *[other] { $page_count } pages
    }, so there is no page { $first } to reprocess.
reprocess-page-range = Page range
