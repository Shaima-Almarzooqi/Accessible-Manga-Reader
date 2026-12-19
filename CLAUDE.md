# Accessible Manga Reader

A Windows app (Python 3.12, wxPython) that turns comic pages into text for screen reader users. Blind people
use it and maintain it, with AI doing the code work: small files, one place per fact, tests that say what
broke.

This fork refactors the code and offers the result to the original project, `upstream`.

## Commands

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python main.py
    .venv\Scripts\python command_line.py "a comic.cbz" "a comic.txt"
    .venv\Scripts\python check.py                layout, lint, types and tests
    .venv\Scripts\python -m tests.test_golden    write the golden files again

Books and settings are in `%APPDATA%\<APP_NAME>`, API keys in the Credential Manager under `APP_NAME`. Change
both before an experiment. `constraints.txt` says exactly which version of everything goes into a build, and `app.spec`
what is packaged: a new folder has to be named there. `self_test.py` checks the packaged app from the inside. A build
writes in `data/project.txt` which project it looks to for updates.

## Rules

- A refactor changes no behaviour: same requests, same spoken text, same files. A fix is a commit of its own.
- Settings, books and banks of released versions keep loading. No other support for old formats.
- No feature disappears without a decision written down here.
- Models, services, languages, prompts and sentences are data, not code. Every sentence is in `locale/`. Only the
  languages a script can be written in have their English names: those go to the model, and any other can be typed.
- KISS, YAGNI, DRY. Rather delete than add, rather the standard library than a dependency.
- Catch only what you expect and can act on. `except Exception` belongs at the edge of a thread or window,
  and is logged. The user hears one sentence: what happened, where, what to do.
- `core` never imports `gui` or wx. Windows show and ask; `core` decides.
- Split a function over about 50 lines or a module over about 400 by subject.
- A model may think as much as it wants, as long as it stays quick; what it thinks never reaches the text.
- Comments say why, in a line or two. What was measured or tried is in `quality/README.md` and nowhere else: no
  results, dates or stories in code, data or prompts.
- Every control has a name, every action a key, focus lands where reading continues.
- Documents are short: what a reader needs now, no history and no argument. English everywhere.

## Where things are

    main.py                the app with its windows; command_line.py: without them, packaged as amr.exe
    core/config.py         who the app is, where its files are
    core/app_settings.py   what the reader chose: a TypedDict with its defaults
    core/key_store.py      API keys
    core/data.py           reads data/
    core/cutting.py        where the pictures on a page are
    core/texts.py          tr("key", name=value), from locale/
    core/languages.py      language tags and reading direction
    core/services/    catalog: what data/ says; client: the one request loop; gemini, anthropic, openai:
                      a protocol each; rotation: several keys as one; connect: from settings to a client;
                      sight: can a model see
    core/prompts/     build a request, read an answer, repair labels
    core/reading/     run: one run over a book; batches; checking: a look at a whole story when it is told;
                      bank and pictures: its people; spending: the tokens it took
    core/series/      the character bank: titles, store, people, notes
    core/library/     the books: book (one, with its file), shelves (the list), status, ranges. Everybody who has
                      a book open has the same Book
    core/importing/   sources, images and archives (the pages in them), copying (all or none), importing
    core/exporting/   outline: a book as headings and lines; a module per format made from that. web is also what
                      the reader shows as a web page and what the PDF is printed from
    core/speech/      reading a book aloud into an MP3. voices: what any voice does, and what the reader chose;
                      gemini and kokoro: the two who speak; text: what is read; recording: from lines to a file
    core/updating/    releases: what is on GitHub; copies: which kind of copy this is; download; applying
    core/book_view.py the text of a book and the way through it: whole, by page, by panel
    core/ask.py       a question about a page; core/conversation.py: those with their answers, as a web page
    core/jobs.py      which book is being read; core/running.py: whether the app is open; core/diagnostics.py: the log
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

Every module is refactored. `pyproject.toml` has no exceptions to ruff and mypy, and gets none: what is meant stands
in the code itself, with its reason.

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

Each with its checks green, documents true and a push.

### Open

- Not tried, for want of credit: faster and cheaper answers at Google and OpenAI, what OpenAI keeps of a request, and
  its models at checking a story.
- Not known: how much Google allows a day without payment (others report 20 requests for Hydrogen), and whether its
  terms, which want paid use in the EEA, Switzerland and the UK, mean a reader with a key of their own.

### Improvements

The aim of a story: who sees a comic takes in the picture and the words at once, and a blind reader should too. So they
come together in the prose, with the mood of the drawing, and never a word about panels, balloons or pictures.

By expected gain. Measure each with `quality/`.

1. A cast list per book: looks first, a name once the story gives it, no plot.
2. Check a script in panel style too: mostly who speaks.
3. A short prompt for panels, 135 words instead of 3,034.
4. Answers as JSON where a service supports it; `core/prompts/labels.py` can go then.

Left out: Japanese in Kokoro's voices. eSpeak cannot read kanji, and `pyopenjtalk-plus`, which can, has no build for
ARM. Gemini speaks it.

## Upstream

- Fetch `upstream` at the start of a step and merge what is new.
- A small fix for upstream branches from `upstream/main`, one defect per pull request.
- The owner of this fork approves every text before it is sent there.
