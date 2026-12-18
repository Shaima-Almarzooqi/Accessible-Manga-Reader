library-remove-images =
    Remove the imported images '{ $title }' and their processed pages from the library? The original image files on disk are not affected.
library-remove-folder =
    Remove the imported folder '{ $title }' and its processed pages from the library? The original folder on disk is not affected.
library-remove-book =
    Delete the book '{ $title }' and all its processed pages from the library? The original file on disk is not affected.
library-folder = Folder
library-imported =
    Imported { $imported } { $imported ->
        [one] book
       *[other] books
    }.
library-already-your-library =
    { $already } { $already ->
        [one] was
       *[other] were
    } already in your library.
library-could-not-imported = { $failed } could not be imported:
library-select-book-choose-process = Select a book and choose Process to start reading it.
library-library = &Library:
library-read = &Read
library-process = &Process
library-still-being-processed-quit =
    '{ $current_title }' is still being processed. Quit anyway? Pages already converted are saved, and you can carry on later with Process again.
library-still-processing = Still processing
library-import-archive-or-pdf = Import &archive or PDF...
library-import-cbz-zip-or = Import a CBZ, ZIP, or PDF file
library-import-image-files = Import &image files...
library-import-batch-image-files = Import a batch of image files as one book
library-import-folder-images = Import &folder of images...
library-import-all-images-inside = Import all images inside a folder as one book
library-settings = &Settings...
library-exit = E&xit
library-file = &File
library-process-or-resume = &Process or resume
library-reading-options-book = Reading &options for this book...
library-script-style-series-character = Script style, series, character bank and AI instructions
library-character-bank-series = Character &bank for this series...
library-characters-series-shares-between = The characters this series shares between its books
library-reprocess-pages = Reprocess pa&ges...
library-clear-processed-pages-process =
    Clear the processed pages and process the whole book again, for example after changing AI instructions or verbosity
library-export = &Export
library-save-selected-book-another = Save the selected book in another format
library-free-up-space-remove = &Free up space (remove page images)...
library-delete-stored-page-images =
    Delete the stored page images of a fully processed book; reading is unaffected
library-move-up = Move &up
library-move-book-place-up = Move this book one place up your list
library-move-down = Move do&wn
library-move-book-place-down = Move this book one place down your list
library-mark-as-finished-reading = &Mark as finished reading
library-mark-book-as-you = Mark this book as one you have finished
library-rename = Re&name...
library-delete = &Delete...
library-book = &Book
library-user-manual = &User manual
library-step-by-step-guide = A step-by-step guide to setting up and using the app
library-visit-project-page-on = &Visit project page on GitHub
library-open-projects-page-your = Open the project's page in your web browser
library-report-problem = &Report a problem
library-open-page-reporting-issue = Open the page for reporting an issue or suggestion
library-contact-developer-by-email = &Contact developer by email...
library-show-developers-email-address = Show the developer's email address
library-about = &About { $app_name }
library-help = &Help
library-welcome-accessible-manga-reader =
    Welcome to Accessible Manga Reader. Before processing a book, open Settings from the File menu and enter an API key. Gemini is the default provider: you can get a free Gemini API key at aistudio.google.com with no credit card required.
library-welcome = Welcome
library-select-book-library-first = Select a book in the library first.
library-several-items-selected-select =
    Several items are selected. Select a single one for this action.
library-import-archive-or-pdf-title = Import archive or PDF
library-import-image-files-select = Import image files (select all pages of the book)
library-image-batch = Image batch
library-import-folder-images-title = Import a folder of images
library-import = Import
library-book-already-your-library =
    This book is already in your library, so the existing copy was selected.
library-already-imported = Already imported
library-importing = Importing
library-importing-button = Importing { $title }...
library-importing-page = Importing page { $done } of { $total }...
library-import-failed = Import failed: { $error }
library-imported-pages-process-book =
    Imported { $count ->
        [one] { $count } page
       *[other] { $count } pages
    }. Process the book now? You can give the AI optional instructions first, such as content to include or leave out. Character names and descriptions are kept in the character bank. Processing may take a while; you can cancel and resume at any point.
library-import-complete = Import complete
library-enter-api-key-settings =
    Enter an API key in Settings first (File menu, then Settings, or Alt+S). Gemini keys are free at aistudio.google.com.
library-api-key-required = API key required
library-book-already-fully-processed =
    This book is already fully processed. To apply new AI instructions, a new verbosity level, or another script style to it, use Reprocess pages in the Book menu.
library-has-unprocessed-pages-but =
    '{ $title }' has unprocessed pages but its page images were removed to free space. Delete the book and import the original file to continue.
library-books-page-images-have = This book's page images have already been removed.
library-free-up-space = Free up space
library-not-fully-processed-yet =
    '{ $title }' is not fully processed yet. The page images are needed to finish processing, so finish (or delete the book) before removing them.
library-remove-stored-page-images =
    Remove the stored page images of '{ $title }' to free about { $size_mb } MB? Reading is unaffected -- the text is kept. Processing it again later (for example Reprocess after changing settings) would require importing the original file again.
library-removed-mb = Removed { $size_mb } MB.
library-has-no-stored-page =
    '{ $title }' has no stored page images (they were removed to free space), so it cannot be processed again. Delete the book and import the original file to reprocess.
library-enter-api-key-settings-first =
    Enter an API key in Settings first (File menu, then Settings, or Alt+S).
library-those-pages-have-not =
    Those pages have not been processed yet, so there is nothing to replace. Use Process to work through the pages that are still waiting.
library-has-not-been-processed =
    '{ $title }' has not been processed yet, so there is nothing to read. Process it now?
library-not-processed-yet = Not processed yet
library-has-pages-processed-what =
    '{ $title }' has { $done } of { $page_count ->
        [one] { $page_count } page
       *[other] { $page_count } pages
    } processed. What would you like to do?
library-partially-processed = Partially processed
library-read-now = &Read now
library-resume-processing = Resume &processing
library-mark-could-not-saved =
    The mark could not be saved. The book's folder may have been moved, removed, or made read-only.
library-new-title = New title:
library-rename-book = Rename book
library-select-at-least-item = Select at least one item to remove.
library-remove-these-items-all =
    Remove these { $selected } items and all their processed pages from the library? The original files on disk are not affected.
library-remove-from-library = Remove from library
library-about-text =
    { $app_name }
    Version { $app_version }

    A manga and comic reader for blind readers. Pages are described panel by panel by an AI vision model, following proper manga reading order, with speaker-attributed dialogue, sound effects, and silent-panel descriptions.

    Processed books are cached on this computer, so each book only needs to be processed once.

    Free software under the GNU General Public License, version 3 or later. It uses other people's work too: see THIRD-PARTY-NOTICES.md in the project for the full list and their licences.
library-about-title = About { $app_name }
library-user-manual-of = { $app_name } - User Manual
library-could-not-open-manual = Could not open the manual: { $error }
library-user-manual-title = User manual
library-built-view-not-available =
    The built-in view is not available on this system, so the manual was opened in your web browser instead.
library-still-being-processed-update =
    '{ $current_title }' is still being processed. The update needs the app to close, so let it finish first.
library-resume-processing-button = &Resume processing
library-reading-options = Reading &options...
library-delete-these-items = &Delete these { $selected } items...
library-contact-developer-by-email-title = Contact developer by email
library-email-address = Email address:
library-copy-email-address = &Copy email address
library-open-email-program = &Open in email program
library-close = Close
library-email-address-copied = Email address copied.
library-contact-developer = Contact developer
library-could-not-access-clipboard = Could not access the clipboard.
library-downloading-version = Downloading version { $version }
library-progress = &Progress:
library-downloading = Downloading { $name }.
library-cancelled-nothing-was-changed = Cancelled. Nothing was changed.
library-download-finished-installing = Download finished. Installing.
library-could-not-install-update = Could not install the update: { $error }
library-nothing-was-changed-so = Nothing was changed, so the app still works.
library-percent-downloaded = { $percent } percent downloaded.
library-closing-so-update-can = Closing so the update can finish. The app will reopen by itself.
library-update-available = Update available
library-version-available-you-using =
    Version { $version } of { $app_name } is available. You are using version { $app_version }.
library-what-changed = What changed:
library-no-release-notes = (No release notes.)
library-install-now-app-will = Install it now? The app will close and reopen.
library-windows-will-ask-permission =
    Windows will ask for permission, because the app is installed for everyone on this computer.
library-open-download-page-instead = Open the download page instead?
library-open-download-page-your = Open the download page in your web browser?
library-do-not-remind-me = &Do not remind me about this version again
library-install-now = &Install now
library-open-download-page = Open &download page
library-yes = &Yes
library-not-now = &Not now
library-being-processed-right-now =
    '{ $title }' is being processed right now. Wait for it to finish, or cancel it in the processing window, before changing it.
library-series-being-processed =
    '{ $title }' is being processed right now and adds to this series. Wait for it to finish, or cancel it in the processing window, before changing the series.
library-still-being-processed-only =
    '{ $title }' is still being processed. Only one book is processed at a time, so wait for it to finish or cancel it first.
library-no-pages = no pages
library-pages =
    { $page_count ->
        [one] { $page_count } page
       *[other] { $page_count } pages
    }
library-ready-read-pages =
    ready to read, { $page_count ->
        [one] { $page_count } page
       *[other] { $page_count } pages
    }
library-pages-processed =
    { $processed_count } of { $page_count ->
        [one] { $page_count } page
       *[other] { $page_count } pages
    } processed
library-status-busy = being processed now, { $status }
library-status-finished = finished, { $status }
library-a-book = A book
