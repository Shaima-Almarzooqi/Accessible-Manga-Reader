# Accessible Manga Reader

A Windows app (Python 3.12, wxPython) that turns comic pages into text for screen reader users. Blind people
use it and maintain it, with AI doing the code work: small files, one place per fact, tests that say what
broke.

This fork refactors the code and offers the result to the original project, `upstream`.

## Commands

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python main.py
    .venv\Scripts\python check.py                layout, lint, types and tests
    .venv\Scripts\python -m tests.test_golden    write the golden files again

Books and settings are in `%APPDATA%\<APP_NAME>`, API keys in the Credential Manager under `APP_NAME`. Change
both before an experiment. `.github/workflows` builds with PyInstaller; a new folder needs `--add-data`
there, and `self_test.py` checks the packaged app from the inside.

## Rules

- A refactor changes no behaviour: same requests, same spoken text, same files. A fix is a commit of its own.
- Settings, books and banks of released versions keep loading. No other support for old formats.
- No feature disappears without a decision written down here.
- Models, services, languages, prompts and sentences are data, not code.
- KISS, YAGNI, DRY. Rather delete than add, rather the standard library than a dependency.
- Catch only what you expect and can act on. `except Exception` belongs at the edge of a thread or window,
  and is logged. The user hears one sentence: what happened, where, what to do.
- `core` never imports `gui` or wx. Windows show and ask; `core` decides.
- Split a function over about 50 lines or a module over about 400 by subject.
- A model may think as much as it wants, as long as it stays quick; what it thinks never reaches the text.
- Comments say why. A measurement names model, pages and date.
- Every control has a name, every action a key, focus lands where reading continues.
- Documents are short: what a reader needs now, no history and no argument. English everywhere.

## Where things are

    core/config.py         who the app is, where its files are
    core/app_settings.py   what the reader chose: a TypedDict with its defaults
    core/key_store.py      API keys
    core/data.py           reads data/
    core/cutting.py        where the pictures on a page are
    core/texts.py          tr("key", name=value), from locale/
    core/languages.py      language tags and reading direction
    core/services/    catalog: what data/ says; client: the one request loop; gemini, anthropic, openai:
                      a protocol each; rotation: several keys as one; connect: from settings to a client
    core/prompts/     build a request, read an answer, repair labels
    core/reading/     run: one run over a book; batches; checking: a look at a whole story when it is told;
                      bank and pictures: its people
    core/series/      the character bank: titles, store, people, notes
    core/library/     the books: book (one, with its file), shelves (the list), status, ranges. Everybody who has
                      a book open has the same Book
    core/importing/   sources, images (the pages in them), copying (all or none), importing
    core/exporting/   outline: a book as headings and lines; a module per format made from that. web is also what
                      the reader shows as a web page and what the PDF is printed from
    core/speech/      reading a book aloud into an MP3. voices: what any voice does, and what the reader chose;
                      gemini and kokoro: the two who speak; text: what is read; recording: from lines to a file
    core/updating/    releases: what is on GitHub; copies: which kind of copy this is; download; applying
    core/book_view.py the text of a book and the way through it: whole, by page, by panel
    core/ask.py       a question about a page; core/jobs.py: which book is being read; core/diagnostics.py: the log
    data/             services, models, voices and languages in TOML; prompts/ for every text to a model
    locale/           per language the sentences (.ftl, Project Fluent) and manual.html
    gui/library/      the main window: window (list and keys), menus (every command once), importing,
                      reading, shelf (keeping order), about (help)
    gui/bank/         the character bank: characters, pictures, books, choose (a series)
    gui/processing/   the window a book is processed in: window (the run), pages (those that are done)
    gui/reader/       the window a book is read in: window, pages (going through the text), work (all
                      else that can be done with the book), menus
    gui/settings/     the settings window: dialog, a module per page
    gui/exporting/    the Export menu, and saving (how it went)
    gui/speech/       options: the window before a recording, with voices, sample and download as its parts;
                      recording: the window during it
    gui/updating/     offer (when the app starts), dialog, download
    gui/              every other window, one per module; bases, commands, fields, page_choice, messages, busy,
                      mistakes, keys and file_types are what they share. bases has the windows that show work
    quality/          measures how well a model reads and tells; not shipped

Not refactored yet is what `pyproject.toml` lists as an exception to ruff and mypy. A module leaves that list
when it is done, and a new one never joins it.

- **A model or service** is an entry in `data/models.toml` and `data/services.toml`; a service also has two
  settings in `app_settings.py`. What a model is good for, and whether it may check a story, is there only after it
  was measured with `quality/`.
- **A prompt** is sent as it stands, with the names in braces filled in. A line starting with `#` is not
  sent: it says which mistake of a model the next rule prevents. Write one with every rule you add.

## Tests

- One file per module; a name states the behaviour. Try a new test once against broken code.
- Use a window through its labels, menus and keys, so a test survives moving the code behind them.
- The app catches what goes wrong on a thread. So an assertion in a stand-in that runs there is kept and raised
  again by the test, as in `tests/test_processing_window.py`.
- A defect gets a failing test first. A test never counts on the clock: the computer can be busy.
- Golden files hold what is sent to a model, word for word. They change only in a commit that means it.
- No network: use the `internet` fixture. Use `questions` for message boxes.
- Tests open their windows on a Windows desktop of their own (`tests/own_desktop.py`). On the normal one they
  take the focus and slow a screen reader down, even unseen. A script that opens a window goes there too. Sound is
  not held back there.
- `test_windows.py` opens every window unseen: names, Alt letters, Enter and Escape.
- `test_texts.py` finds sentences that are missing, unused or lack a value, in every language.

## To do

Steps, each with its checks green, documents true and a push:

10. What else is an exception in `pyproject.toml`: `core/ask.py`, `core/diagnostics.py` and their tests.
11. The defects and improvements below.

### Defects

Each in the step that touches its part, or in step 11.

- In panel style a request knows nothing of the page before, so a scene loses who was talking.
  `_ending_before`, `core/reading/run.py`.
- The model that mixes people up also picks their reference picture, and the first one is never replaced.
- The prompt has the model use the reader's names before the story reveals them: a spoiler.
- The western prompt says such comics are mostly in colour.
- A webtoon strip goes to a model in pieces, but whole to a service that takes few images, which shrinks it to a
  thread. Not tried on a real one.
- OpenAI was never tried, for want of credit: not how many images it takes (`pictures` in `data/services.toml`), nor
  how well it reads. OpenRouter still starts with a free model that was not tried either.
- What Google allows a day without payment is left to readers to find out: all tests were paid. Sites report 20
  requests a day for Gemini 4 Hydrogen, the default; Google names no number.
- Google's terms let only paid use into an app that is offered to people in the EEA, Switzerland or the UK. Here every
  reader brings a key of their own; whether that rule means them is not clear.
- A model at OpenAI's protocol that was not tried (`thinking` in `data/models.toml`) gets no room to think on top of
  the script, so it can spend all its tokens and answer nothing.
- Together does not say which models can see, so its list has blind ones.
- The updater looks at upstream, so a build of this fork would replace itself with upstream's.
- Dependencies have no upper versions, so two builds of one commit can differ.
- A picture that is taken out of a character bank stays on disk.
- A recording that takes the place of a file which is open in a player fails at the very end, and is lost.
- How long a recording becomes is guessed from its words, which Chinese and Japanese do not separate.
- NVDA freezes for a moment when the app opens or returns, says a user. Not reproduced. Suspects: all
  scripts are loaded for the library list, and one edit field holds a whole book.
- Not in `locale/` yet: the character of voices, Kokoro's languages, the names of services and languages, "This
  book" for a book without a title, a missing key in `core/services/connect.py`, and "and" in `core/exporting/pdf.py`.

### Improvements

By expected gain. Measure each with `quality/`.

The aim of a story: the owner, blind from birth, wants a comic to read as organically as it must look. Who sees one
takes in the picture and the words at once. So they come together in the prose, with the mood of the drawing and of
the page as a whole, and never a word about panels, balloons or pictures.

1. A cast list per book: looks first, a name once the story gives it, no plot.
2. Check a script in panel style too, as a story is: mostly who speaks.
3. The short prompt for panels, 135 words instead of 3,034, after its spoiler is gone.
4. Test in Settings whether a model can see, and say when it was never tried on a story.
5. Prompt caching, batch requests, and what a book cost.
6. Answers as JSON where a service supports it; `core/prompts/labels.py` can go then.
7. Choose pages before the first run, to skip adverts and spoilers.
8. EPUB and CBR as input, if readers ask.

## Upstream

- Fetch `upstream` at the start of a step and merge what is new.
- A small fix for upstream branches from `upstream/main`, one defect per pull request.
- The owner of this fork approves every text before it is sent there.
