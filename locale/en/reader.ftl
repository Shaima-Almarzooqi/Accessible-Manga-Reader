reader-text = &Text:
reader-first = &First
reader-previous = &Previous
reader-next = &Next
reader-last = &Last
reader-go-page = &Go to page...
reader-export = E&xport...
reader-ask = &Ask...
reader-html-view = &HTML view
reader-first-page = &First page
reader-last-page = &Last page
reader-find = F&ind...
reader-navigate = Nav&igate
reader-entire-book = Entire &book
reader-page-at-time = One &page at a time
reader-panel-at-time = One pa&nel at a time
reader-show-panel-labels = Show panel &labels
reader-show-panel-n-position =
    Show Panel N and position markers in the text; off reads as a continuous narrative
reader-ask-about-page = &Ask about this page...
reader-ask-ai-question-about =
    Ask the AI a question about the current page; it looks at the page image again to answer
reader-open-html-view = Open &HTML view
reader-open-book-html-window =
    Open the book in an HTML window with pages and panels as headings, for browse-mode navigation
reader-view = &View
reader-reprocess-pages = &Reprocess pages...
reader-send-page-range-pages =
    Send this page, a range of pages, or the whole book to the AI again to replace the script
reader-import-more-pages = &Import more pages...
reader-add-more-image-files = Add more image files to the end of this book
reader-export-button = &Export
reader-save-book-another-format = Save this book in another format
reader-close-reader = &Close reader
reader-book = &Book
reader-page = Page { $current_page } of { $page_count }
reader-page-panel =
    Page { $current_page } of { $page_count }, panel { $current_panel } of { $panel_count }
reader-page-number = Page number (1 to { $page_count }):
reader-go-page-title = Go to page
reader-no-such-page = There is no page { $typed }.
reader-find-searches-whole-book =
    Find searches the whole book, so switch the View menu to Entire book first.
reader-find-title = Find
reader-find-text = Find text:
reader-was-not-found = '{ $needle }' was not found.
reader-asking-needs-original-page =
    Asking needs the original page images, and this book's images were removed to free space. Delete the book and import the original file to use Ask.
reader-import-more-image-files =
    Import more image files (they are added after the current last page)
reader-those-images-could-not = Those images could not be added: { $error }
reader-import-more-pages-title = Import more pages
reader-pages-added =
    { $added ->
        [one] { $added } page added, now { $first_new }. Process it now?
       *[other] { $added } pages added, now { $first_new } to { $page_count }. Process them now?
    }
reader-reprocessing-needs-original-page =
    Reprocessing needs the original page images, and this book's images were removed to free space. Delete the book and import the original file to reprocess it.
reader-those-pages-have-not =
    Those pages have not been processed yet, so there is nothing to replace.
reader-html-view-of = { $title } - HTML view
reader-could-not-create-html = Could not create the HTML view: { $error }
reader-html-view-title = HTML view
reader-built-html-view-not =
    The built-in HTML view is not available on this system, so the document was opened in your web browser instead.
