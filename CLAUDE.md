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
- Comments say why. A measurement names model, pages and date.
- Every control has a name, every action a key, focus lands where reading continues.
- Documents are short: what a reader needs now, no history and no argument. English everywhere.

## Where things are

    core/config.py         who the app is, where its files are
    core/app_settings.py   what the reader chose: a TypedDict with its defaults
    core/key_store.py      API keys
    core/data.py           reads data/
    core/texts.py          tr("key", name=value), from locale/
    core/languages.py      language tags and reading direction
    core/services/    catalog: what data/ says; client: the one request loop; gemini, anthropic, openai:
                      a protocol each; rotation: several keys as one; connect: from settings to a client
    core/prompts/     build a request, read an answer, repair labels
    core/reading/     run: one run over a book; batches; bank and pictures: its people
    core/series/      the character bank: titles, store, people, notes
    core/book_view.py the text of a book and the way through it: whole, by page, by panel
    data/             services, models and languages in TOML; prompts/ for every text to a model
    locale/           per language the sentences (.ftl, Project Fluent) and manual.html
    gui/library/      the main window: window (list and keys), menus (every command once), importing,
                      reading, shelf (keeping order), about (help), updating
    gui/bank/         the character bank: characters, pictures, books, choose (a series)
    gui/processing/   the window a book is processed in: window (the run), pages (those that are done)
    gui/reader/       the window a book is read in: window, pages (going through the text), work (all
                      else that can be done with the book), menus
    gui/settings/     the settings window: dialog, a module per page
    gui/              every other window, one per module; bases, commands, fields, messages, busy,
                      mistakes, keys and file_types are what they share
    quality/          measures how well a model reads; not shipped

Not refactored yet is what `pyproject.toml` lists as an exception to ruff and mypy. A module leaves that list
when it is done, and a new one never joins it.

- **A model or service** is an entry in `data/models.toml` and `data/services.toml`; a service also has two
  settings in `app_settings.py`.
- **A prompt** is sent as it stands, with the names in braces filled in. A line starting with `#` is not
  sent: it says which mistake of a model the next rule prevents. Write one with every rule you add.

## Tests

- One file per module; a name states the behaviour. Try a new test once against broken code.
- Use a window through its labels, menus and keys, so a test survives moving the code behind them.
- The app catches what goes wrong on a thread. So an assertion in a stand-in that runs there is kept and raised
  again by the test, as in `tests/test_processing_window.py`.
- A defect gets a failing test first.
- Golden files hold what is sent to a model, word for word. They change only in a commit that means it.
- No network: use the `internet` fixture. Use `questions` for message boxes.
- Tests open their windows on a Windows desktop of their own (`tests/own_desktop.py`). On the normal one they
  take the focus and slow a screen reader down, even unseen. A script that opens a window goes there too.
- `test_windows.py` opens every window unseen: names, Alt letters, Enter and Escape.
- `test_texts.py` finds sentences that are missing, unused or lack a value, in every language.

## To do

Steps, each with its checks green, documents true and a push:

9. Speech, export, import, library and update, a package each, with the windows that belong to them: those three
   in `gui/` that are still an exception in `pyproject.toml`. Objects that hold each other, no mixins. In the
   library one `Book` per folder, shared by all who use it: see the defect about copies.
10. The defects and improvements below.

### Defects

Each in the step that touches its part, or in step 10.

- In panel style a request knows nothing of the page before, so a scene loses who was talking.
  `_ending_before`, `core/reading/run.py`.
- The model that mixes people up also picks their reference picture, and the first one is never replaced.
- The prompt has the model use the reader's names before the story reveals them: a spoiler.
- The rules for balloons name a `<THINKING>` form that the story prompt and the question prompt do not
  explain. Expected failure in `tests/test_prompt_build.py`.
- The western prompt says such comics are mostly in colour.
- An import is not all or nothing: one that fails leaves a book without pages or with only the first ones, and
  trying again says it is already there. A folder without images becomes a book too, and an error without words
  counts as success. A book whose images were removed must keep its text when importing it again fails.
- Pages are shrunk to 1568 px and saved as JPEG again. A webtoon strip of 800 x 12000 becomes unreadable.
- A transparent page turns black, its lettering too.
- A PDF export can leave its folder in `%TEMP%`, the text of the book included: Edge still holds it and
  `rmtree` in `core/export.py` ignores that.
- Only Gemini has a cap on reasoning; elsewhere a model can spend everything on it and answer nothing.
- Together does not say which models can see, so its list has blind ones.
- An update is installed with administrator rights after a check of its size only. Check GitHub's SHA-256.
- The updater looks at upstream, so a build of this fork would replace itself with upstream's.
- Dependencies have no upper versions, so two builds of one commit can differ.
- Pages that are read again are forgotten first. When the run then fails, on a used up key for one, the old text
  is gone as well. Keep it with the book until the new text is there.
- Several windows and a run each hold a copy of a book, and saving writes all of it. So a book that is renamed
  or moved while it is read gets its old title and place back.
- A picture that is taken out of a character bank stays on disk.
- Pages added to a book of images in the reader are shrunk by the defaults, not by the settings.
- NVDA freezes for a moment when the app opens or returns, says a user. Not reproduced. Suspects: all
  scripts are loaded for the library list, and one edit field holds a whole book.
- Not in `locale/` yet: the character of voices, Kokoro's languages, the names of services and languages.

### Improvements

By expected gain. Measure each with `quality/`.

1. A real story. The owner, blind from birth, wants a comic to read as organically as it must look: who sees one takes
   in the picture and the words at once. So they come together in the prose, a gesture in the sentence somebody
   says, a place when it is new or matters, and never a word about panels, balloons or pictures. Not mechanical. The story prompt asks for prose, but also for a marker per panel and each balloon
   as a quote of its own, and that makes it a list in sentences. To try: first the script per panel, which can be
   checked, then a second request, of text only, that turns a whole scene into a story and invents nothing. The
   script stays for questions and for who wants it. One point of view per scene, as a novelist would choose. How
   much is described is the reader's choice: too much is as bad as too little. Others went this way per page, and
   mostly mixed up people, changed the order and made things up: arxiv.org/abs/2503.23344. She judges samples of the books in `quality/books`.
2. A cast list per book: looks first, a name once the story gives it, no plot.
3. A tested model, prompt and effort per service as the default.
4. The short prompt, 135 words instead of 3,034, after its spoiler is gone.
5. Ask a second time who speaks, with the whole scene in view, and mark where the answers differ.
6. Compare panels and balloons with the page before accepting a script.
7. Send the original image, a long strip in overlapping pieces.
8. Test in Settings whether a model can see.
9. Prompt caching, batch requests, and what a book cost.
10. Answers as JSON where a service supports it; `core/prompts/labels.py` can go then.
11. Choose pages before the first run, to skip adverts and spoilers.
12. EPUB and CBR as input, if readers ask.

## Upstream

- Fetch `upstream` at the start of a step and merge what is new.
- A small fix for upstream branches from `upstream/main`, one defect per pull request.
- The owner of this fork approves every text before it is sent there.
