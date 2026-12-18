"""The in-app user manual, shown from the Help menu.

The manual is HTML so screen reader browse mode can navigate it by heading.
"""

from core import config

_MANUAL_BODY = """
<h1>Accessible Manga Reader — User Manual</h1>

<h2>What you need</h2>
<p>Accessible Manga Reader reads comic files already stored on your
computer. Supported sources are:</p>
<ul>
<li>CBZ or ZIP archives containing page images</li>
<li>PDF files</li>
<li>Folders of page images</li>
<li>Individual image files, with one image per page</li>
</ul>
<p>CBR and RAR archives are not supported. Convert them to CBZ before
importing them.</p>

<h2>What the app does</h2>
<p>The app sends each page to an AI service and converts the result into
screen-reader-accessible text. It can write a panel-by-panel description or
continuous story narration. Both styles include dialogue, captions, sound
effects, and other visual details.</p>
<p>Reading order is based on the comic type selected in Settings. The app
supports manga, manhwa, manhua, webtoons, and Western comics.</p>

<h2>Step 1: Get an API key</h2>
<p>An API key is a credential that allows the app to use an AI service.
Choose one of the supported providers below.</p>

<h3>Google Gemini</h3>
<ol>
<li>Go to <a href="https://aistudio.google.com">Google AI Studio</a>
and sign in.</li>
<li>Select Get API key, then Create API key.</li>
<li>Choose a Google Cloud project. Create a project if you do not have
one.</li>
<li>Create the key and copy it.</li>
</ol>
<p>Gemini limits are applied per Google Cloud project. If you use several
keys, each key must belong to a different project to provide a separate
allowance. Keys from the same project share one allowance.</p>

<h3>Anthropic</h3>
<p>Anthropic API use requires prepaid credit. A Claude Pro or Max
subscription does not include API usage.</p>
<ol>
<li>Go to
<a href="https://console.anthropic.com">console.anthropic.com</a> and
create an account.</li>
<li>Open Settings, then Billing, and add credit.</li>
<li>Open Settings, then API Keys, and select Create Key.</li>
<li>Copy the key when it is shown. Anthropic does not show the full key
again.</li>
</ol>

<h3>OpenAI</h3>
<p>OpenAI API use requires prepaid credit. A ChatGPT Plus subscription
does not include API usage.</p>
<ol>
<li>Go to
<a href="https://platform.openai.com">platform.openai.com</a> and sign
in.</li>
<li>Open Settings, then Billing. Add a payment method and buy credit.</li>
<li>Open the API keys page and select Create new secret key.</li>
<li>Copy the key when it is shown. OpenAI does not show the full key
again.</li>
</ol>

<h3>OpenRouter</h3>
<ol>
<li>Go to <a href="https://openrouter.ai">openrouter.ai</a> and create
an account.</li>
<li>Open Keys from the account menu and create a key.</li>
<li>Copy the key.</li>
</ol>
<p>OpenRouter offers paid and free models. The available free models and
their limits can change. Accessible Manga Reader requires a model that
accepts images. Use Refresh model list in Settings to list compatible
models for your account.</p>

<h2>Step 2: Enter the API key</h2>
<ol>
<li>Open Accessible Manga Reader.</li>
<li>Press Alt+S to open Settings.</li>
<li>On the AI engine tab, choose the provider.</li>
<li>Select Add a key, paste the key, and select OK. Repeat this step to
add more keys.</li>
<li>Select OK to save the settings.</li>
</ol>
<p>Each saved key is listed by position and its last four characters. Use
Edit the selected key or Remove the selected key to change the list. A new
key is added at the end. The app does not limit how many keys a service can
hold. When one key reaches a limit, the app tries the next key. Keys are
kept in the Windows Credential Manager, encrypted for your Windows account,
and are sent only to the selected provider.</p>

<h3>Or keep your keys in environment variables</h3>
<p>If no key is saved for a service, the app uses the environment variable
that other programs use for it:</p>
<ul>
<li>Gemini: GEMINI_API_KEY</li>
<li>Claude: ANTHROPIC_API_KEY</li>
<li>ChatGPT: OPENAI_API_KEY</li>
<li>OpenRouter: OPENROUTER_API_KEY</li>
<li>Other OpenAI-compatible service: TOGETHER_API_KEY, GROQ_API_KEY or
MISTRAL_API_KEY for those services, and CUSTOM_API_KEY for any other
address</li>
</ul>
<p>To set one, open the Start menu, type "environment variables", and choose
Edit environment variables for your account. Select New, enter the name and
your key, and select OK. Then start the app again. The key list in Settings
shows which variable is used.</p>

<h2>Step 3: Add a book</h2>
<p>Open the File menu and choose an import command:</p>
<ul>
<li>Import archive or PDF (Ctrl+O) for CBZ, ZIP, or PDF files</li>
<li>Import image files (Ctrl+I) for selected page images</li>
<li>Import folder of images (Ctrl+Shift+I) for all supported images in a
folder</li>
</ul>
<p>Imported image files are ordered by filename.</p>
<p>You can select one or more archives, PDFs, or folders at a time. Each is
imported as a separate book, which is useful when a series has one chapter
per file or folder. For multiple imports, the app reports the result once at
the end, skips books already in the library, and continues if one item
fails.</p>

<p>Books are listed alphabetically until you reorder them. Use Ctrl+, to
move a selected book up and Ctrl+. to move it down. These commands are also
in the Book menu and the book's context menu. The app remembers the order.
Once you reorder the library, newly imported books go to the bottom.</p>
<p>Press Ctrl+M, or use Mark as finished reading in the Book or context menu,
to mark the selected book as finished. The menu item shows whether the book
is marked. A finished book's library line says "finished" and gives its page
count instead of listing it as ready to read. If some pages are unprocessed,
the line gives the processing progress. Use the same command to clear the
mark.</p>

<h2>Step 4: Process the book</h2>
<ol>
<li>Select the book in the library.</li>
<li>Press Alt+P.</li>
<li>Review the Reading options and select Process.</li>
</ol>
<h3>Reading options</h3>
<p>Reading options opens before a book is processed for the first time. It
holds the book's script style, series, character bank choice, and optional
instructions for the AI. Character names and descriptions belong in the
character bank rather than the instructions box.</p>
<p>Panel-by-panel description presents each panel separately. Continuous
story narration joins action, dialogue, thoughts, captions, sound effects,
and visible text into natural prose. Both styles follow the selected comic
type's reading order and layout rules.</p>
<p>The script style belongs to the book, so different books can use different
styles. Changing the style of a book that has processed pages means reading
it again from page one, and the app asks first. The original page images must
still be stored.</p>
<p>A series remembers its script style, character bank choice, and AI
instructions. The next book assigned to that series opens with the choices
already filled in, and they can be changed for that book.</p>
<p>Open the same window at any time with Reading options for this book in the
Book menu or Ctrl+T. To stop it opening automatically, clear Show reading
options before processing a book on the General tab in Settings.</p>
<p>The app processes pages in batches and saves each completed batch.
Cancelling does not remove completed work. Select Process again to
continue. The same applies after an API limit or temporary server
failure.</p>
<p>Select Read now when processing finishes. The button is also available
after cancellation when at least one page has been processed.</p>

<h3>Read during processing</h3>
<p>The processing window does not block the library or other reader
windows. Use Alt+Tab to return to the library and open another book.</p>
<p>The Converted pages area displays completed pages. Use Page Down and
Page Up, Alt+N and Alt+P, or the Previous page and Next page buttons to
move through them. New pages become available without changing the page
currently displayed.</p>
<p>Only one book can be processed at a time. A book being processed cannot
be renamed, deleted, reprocessed, or cleared with Free up space.</p>

<h2>Character bank</h2>
<p>A character bank stores names, descriptions, and reference pictures for a
series. A book must belong to that series and have Use and update the
character bank selected in its Reading options. This helps the AI keep names
consistent and tell recurring characters apart.</p>
<p>The bank fills while the book is processed. Characters named by the AI in
each batch are saved to the series, and the app cuts reference pictures from
the pages that follow. The first book in a series therefore uses the bank it
is filling.</p>
<p>The processing log names the series in use and reports how many saved
characters and reference pictures went with each request. It also reports
whether the app saved a new reference picture.</p>

<h3>Assign a book to a series</h3>
<p>Open Reading options for this book from the Book menu. Enter or select the
series, then select Use and update the character bank. Character bank for
this series in the Book menu opens the selected bank so you can review its
characters.</p>

<h3>Manage character banks</h3>
<p>Open Settings and select the Character bank tab. Select a series, then use
these buttons:</p>
<ul>
<li>Select Characters in the selected series to add, edit, or remove
characters. A name you enter is used in scripts for books in that series.</li>
<li>Select Books in the selected series to change the books that use the
bank. Tick a book to assign it to the series, or clear the tick to remove it.
A book already assigned elsewhere shows the other series name.</li>
<li>Use Add a series, Rename the selected series, and Remove the selected
series to manage the list of banks.</li>
</ul>
<p>In the character list, select a character and open Pictures of the
selected character. Add a picture, give it a short description, or remove a
picture. The description lets a screen reader user identify the picture. The
first picture in the list is the one sent to the AI. To choose a different
one, select it and use Move up.</p>
<p>For a book already assigned to a series, the app tries to create a
reference picture when it processes a known character that has no picture.
Pictures stay on this computer. A processing request includes no more than
one picture per character and 12 pictures in total. Character information and
pictures use some of the API allowance.</p>

<h2>Step 5: Read</h2>
<p>Select Read now in the processing window, or select a book in the
library and press Enter or Alt+R.</p>
<p>The View menu contains three reading modes:</p>
<ul>
<li>Entire book: all processed text in one document</li>
<li>One page at a time: one page with its position in the book</li>
<li>One panel at a time: one panel with its page, number, and position</li>
</ul>
<p>In page and panel modes, use Page Down and Page Up to move between
items. Ctrl+Page Down and Ctrl+Page Up move between full pages in every
mode.</p>

<h3>Panel labels</h3>
<p>Panel labels show the panel number and position. Press Ctrl+L or use
View, Show panel labels to show or hide them. This setting changes the
display only; it does not change the saved text. Story narration keeps its
internal panel markers hidden.</p>

<h3>Ask about a page</h3>
<p>Press Ctrl+Q in the reader to ask a question about the current page.
Choose the current page, surrounding pages, or a page range, then select
Ask. The AI uses the stored page images and the book's character notes.</p>
<p>Questions and answers are displayed as headings. In screen reader
browse mode, use H to move through headings, 2 for questions, and 3 for
answers. Ctrl+End moves to the latest exchange.</p>
<p>Each question uses the selected AI service and counts toward its usage
limit. This feature is unavailable after the page images have been
removed with Free up space.</p>

<h3>Speaker attribution</h3>
<p>The AI uses speech-bubble tails and the conventions of the selected
comic type to identify speakers. Attribution can still be incorrect on
crowded or unclear pages. A character bank can improve the result by giving
the AI names, descriptions, and reference pictures.</p>
<p>Use Ctrl+Q to ask about a questionable line. Use Ctrl+R to replace the
processed text for a page.</p>

<h3>Reprocess pages</h3>
<p>Press Ctrl+R in the reader, or choose Reprocess pages from the Book
menu. Reprocess the current page, a page range, or the full book.</p>
<p>When a command asks for a page range, the first page starts at the page
you are on instead of page one.</p>
<p>Reprocessing a page or range keeps the existing character notes.
Reprocessing the full book rebuilds the notes from the first page. A page or
range keeps the book's current style. Change the style in Reading options;
the app then reads the book again from page one.</p>

<h3>Add more image pages</h3>
<p>For books imported from individual images, press Ctrl+I in the reader
to add more pages. New pages are placed after the current last page. This
command is not available for books imported from an archive or PDF.</p>

<h3>HTML view</h3>
<p>Press Ctrl+H to open the full book as structured HTML. Pages are
level-2 headings. Panel-by-panel books also use level-3 panel headings;
story narration reads as prose under each page. In browse mode, use H, 2,
and 3 to navigate the headings that are present. The HTML view can also
save the document to a file.</p>

<h2>Export</h2>
<p>Choose Export from the Book menu in the library or reader. Available
formats are:</p>
<ul>
<li>Text</li>
<li>HTML with page headings and, for panel-by-panel books, panel headings</li>
<li>EPUB with headings and page navigation</li>
<li>Word with heading styles</li>
<li>Tagged PDF with headings and bookmarks</li>
<li>MP3 audio</li>
</ul>
<p>PDF export requires Microsoft Edge or Google Chrome. Ctrl+E exports
text, and Ctrl+Shift+E exports HTML.</p>

<h3>Audio export</h3>
<p>MP3 export supports Gemini 3.8 Flash TTS, Gemini 3.8 Flash-Lite TTS,
and offline Kokoro voices. Gemini uses the configured Gemini API keys.
Kokoro runs on the computer and requires a one-time model and voice
download.</p>
<p>Audio does not announce page numbers by default. Select Say the page
number before each page in the audio window to include them.</p>
<p>The progress window reports the percentage read and an estimated time
remaining. A cancelled export can save the completed audio or discard
it.</p>

<h2>Settings</h2>

<h3>AI engine</h3>
<p>Select the provider, model, API keys, pages per request, and delay
between requests. Use Refresh model list to retrieve models available to
the current account.</p>
<p>The saved-key list identifies each key by its position and last four
characters. Use Add a key, Edit the selected key, and Remove the selected
key to manage the list. A new key is added at the end, and the app does not
limit how many keys a service can hold.</p>
<p>Select How many keys are saved to report the number of API keys held for
each service. Select Test these keys to check whether the service accepts
each key. This does not check how much quota a key has left.</p>

<h3>Verbosity</h3>
<ul>
<li>Concise: short panel descriptions</li>
<li>Detailed: more information about action and expressions</li>
<li>Extensive: detailed composition, poses, backgrounds, and drawn
effects</li>
</ul>
<p>The prompt instructs the model to describe visible content without
adding opinions.</p>

<h3>Reading options</h3>
<p>Reading options belongs to the selected book and contains its script
style, series, character bank choice, and optional instructions for the AI.
Open it from the Book menu or press Ctrl+T. On the General tab, Show reading
options before processing a book controls whether it opens automatically for
a new book.</p>
<p>Panel-by-panel description presents each panel separately. Continuous
story narration joins action, dialogue, thoughts, captions, sound effects,
and visible text into natural prose. Both styles keep the comic's reading
order and layout rules.</p>
<p>A series remembers these choices for its next book. They can still be
changed for an individual book. Book instructions take priority over the
instructions for its comic type. Instruction and verbosity changes affect
pages processed afterwards; use Reprocess pages to replace existing text.</p>

<h3>Output language</h3>
<p>Select a listed language or enter another language. All script content uses
the selected language, including descriptions, dialogue, character names, and
the labels for narration, sound effects, visible text, and thoughts. Label
wording and character name spellings remain consistent throughout a book.</p>
<p>Select Original (same as the comic) to avoid translation. The app
transcribes the comic's text and writes descriptions in the comic's
language. Exports do not assign a language in this mode.</p>

<h3>Comic type</h3>
<ul>
<li>Manga: Japanese right-to-left reading order</li>
<li>Manhwa or Manhua: Korean or Chinese left-to-right reading order</li>
<li>Webtoon: vertical top-to-bottom reading order</li>
<li>Western comic: left-to-right reading order</li>
</ul>
<p>Select the comic type before processing so the correct layout rules
are used.</p>

<h3>Detailed log</h3>
<p>On the General tab, Save a detailed log records each request sent while a
book is processed, each piece of audio, each export, and books and character
banks being saved, renamed, and removed. Open the log folder opens the folder
that holds these files.</p>
<p>The log is off unless it is turned on. Turning it on takes effect at once,
and the newest five log files are kept.</p>
<p>API keys are not written to the log, so a log file can be sent to somebody
helping with a problem. Turn the log on before reproducing the problem and
turn it off afterwards.</p>

<h3>Free up space</h3>
<p>After a book is fully processed, select Free up space from the Book
menu to remove its stored page images. The processed text remains
available. Reprocessing and page questions require the images.</p>

<h3>Updates</h3>
<p>The app checks for updates at startup unless this option is disabled in
Settings. Include beta versions controls whether pre-release versions
are offered.</p>
<p>Installed copies and writable folder copies can apply updates from the
update window. The app downloads the appropriate installer or ZIP,
closes, applies the update, and restarts. Installed updates require
administrator permission because the app is stored in Program Files.</p>
<p>Updates and uninstallation do not remove books, settings, API keys, or
downloaded voices.</p>

<h2>Keyboard shortcuts</h2>
<p>Library:</p>
<ul>
<li>Enter or Alt+R: read the selected book</li>
<li>Alt+P or Ctrl+P: process or continue processing</li>
<li>Alt+S: open Settings</li>
<li>Ctrl+T: open Reading options for the selected book</li>
<li>Ctrl+M: mark or unmark the selected book as finished reading</li>
<li>F2: rename the selected book</li>
<li>Ctrl+, / Ctrl+.: move the selected book up / down</li>
<li>Delete: remove the selected book</li>
<li>Ctrl+A: select all books</li>
<li>Applications key: open the context menu</li>
</ul>
<p>Reader:</p>
<ul>
<li>Page Down / Page Up: next / previous page or panel</li>
<li>Ctrl+Page Down / Ctrl+Page Up: next / previous full page</li>
<li>Alt+P / Alt+N: previous / next</li>
<li>Alt+F / Alt+L: first / last page</li>
<li>Ctrl+Home / Ctrl+End: start / end of the current text control</li>
<li>Alt+G or Ctrl+G: go to a page</li>
<li>Ctrl+F: find text</li>
<li>Ctrl+L: show or hide panel labels</li>
<li>Ctrl+Q: ask about the current page</li>
<li>Ctrl+R: reprocess pages</li>
<li>Ctrl+I: add pages to a book imported from images</li>
<li>Ctrl+E: export as text</li>
<li>Ctrl+Shift+E: export as HTML</li>
<li>Ctrl+H: open HTML view</li>
<li>Alt+C or Escape: close the reader</li>
</ul>

<h2>Troubleshooting</h2>
<ul>
<li>Limit or quota message: wait for the provider's allowance to reset,
then select Process again.</li>
<li>Server error such as 503: wait a few minutes and retry.</li>
<li>Model not found: open Settings, select Refresh model list, and choose
an available model.</li>
<li>Request too large: reduce Pages per request in Settings.</li>
<li>Incorrect or malformed page text: choose another model and reprocess
the affected pages.</li>
</ul>

<h2>Help and feedback</h2>
<p>The Help menu contains links to the project page, issue tracker, and
developer contact information.</p>
"""

_MANUAL_STYLE = """
body { font-family: sans-serif; max-width: 46em; margin: 1em auto;
       padding: 0 1em; line-height: 1.6; }
h1 { font-size: 1.6em; }
h2 { font-size: 1.3em; margin-top: 1.4em; }
h3 { font-size: 1.1em; margin-top: 1em; }
li { margin: 0.3em 0; }
"""


def manual_html():
    """Return the complete user manual as an HTML document."""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        "<title>%s — User Manual</title>\n"
        "<style>%s</style>\n</head>\n<body>\n%s\n</body>\n</html>"
        % (config.APP_NAME, _MANUAL_STYLE, _MANUAL_BODY)
    )
