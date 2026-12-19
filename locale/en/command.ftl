command-what-it-does = Turns a comic into text or sound, with the settings, keys and library of the app. Stopped with Ctrl+C, the same command goes on where it was.
command-comic = a CBZ, CBR, EPUB or PDF file, or a folder with images
command-files = where to save it; the ending says as what: { $endings }. Without one the book is only put in the library
command-pages = read only these pages, and leave out the others until you name them
command-style = panel by panel, or told as a story. A book that is partly read keeps its own
command-language = the language of the text, such as Dutch
command-type = the kind of comic, which says in what order to read it
command-service = the AI service
command-model = a model of that service
command-pace = faster answers for more money (Gemini, OpenAI and Claude Opus), or slower ones for less (Gemini)
command-pages-wrong = these are no pages: { $text }
command-unknown-ending = { $file }: this ending is not known.
command-no-such-folder = There is no folder { $folder }.
command-no-such-comic = There is no { $comic }.
command-app-is-open = The app is open, and would work on the same books. Close it first.
command-book =
    { $title }, { $pages ->
        [one] { $pages } page
       *[other] { $pages } pages
    }.
command-stopped-pages-are-saved = Stopped. The pages that were read are saved; the same command goes on from there.
command-kokoro-does-not-speak = This book is in { $language }, and Kokoro does not speak that. Choose Gemini under Save as audio in the app.
