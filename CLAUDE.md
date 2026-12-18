# Accessible Manga Reader

A Windows desktop app (Python 3.12, wxPython) that turns comic pages into text for screen reader
users. It sends page images to a vision model and stores one script per page: panels in reading
order, who says what, captions, sounds. Blind people use it and blind people maintain it, with AI
doing the code work. Optimise for that: small files, one place per fact, tests that say what broke.

This fork refactors the code base without changing what the app does, fixes the defects listed
below, and offers the result to the original project (`upstream`). Licence: GPL-3.0-or-later.

## Commands

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python main.py                 run the app
    .venv\Scripts\python check.py                every check: layout, lint, types, tests

The app keeps its data in `%APPDATA%\<APP_NAME>`. `tests/conftest.py` points the tests elsewhere; do the
same by hand for an experiment. Building with PyInstaller happens in `.github/workflows`; a new
data file must be added there with `--add-data`, or it is missing from the packaged app.

## Rules

- **Behaviour first.** A refactor commit changes no behaviour: same requests, same spoken text, same
  files on disk. A fix or improvement is a commit of its own, after the refactor of that part.
- **Existing users keep their data.** Settings, books and character banks written by released versions
  keep loading. This is the one place where old formats are supported.
- **No feature disappears** without a decision written down here.
- **Config over code.** Models, services, languages, defaults and prompts are data. Adding a model or
  a service that speaks a known protocol is an edit to a data file, not to Python.
- **KISS, YAGNI, DRY.** No layer, option or fallback without a present use. Two copies of a rule are
  a defect. Prefer deleting to adding; prefer the standard library to a dependency.
- **Fail loudly inside, speak plainly outside.** Catch only the exception you expect, where you can do
  something about it. `except Exception` belongs only at the edge of a thread or window, where it is
  logged. What the user hears is one sentence: what happened, where, what to do now.
- **`core` never imports `gui` or wx.** Windows show and ask; every decision is in `core` and tested.
- **Size is a signal.** A function over about 50 lines or a module over about 400 is split by
  subject, not by length.
- **Comments say why, not what.** A measurement in a comment names model, pages and date.
- **Accessibility is behaviour.** Every control has a name, every action a key, focus lands where
  reading continues. Nothing is conveyed by colour, position or sound alone.
- Code, commits, comments and this file are in English.

## Architecture

Now: `core` (7,700 lines) and `gui` (6,100) are cleanly separated, but inside them the largest units
do too much: `process_book` is 402 lines, `main_frame.py` 1,340, and three service clients repeat
about half of one another's request loop. About 760 sentences of text sit in 30 files, settings are read
by string key in 107 places, nothing has type hints, and all 785 tests are in one file. They cover
`core` for 82% and the windows hardly at all, and about 20 of them read source code instead of
calling it.

Target, one package per capability:

    core/settings/    typed settings: load, save, migrate
    core/services/    ServiceClient with the one request loop; subclasses Gemini, Anthropic,
                      OpenAICompatible only build a payload and read an answer; key rotation; model lists
    core/prompts/     build a request text, parse an answer
    core/reading/     the run over a book: batches, page images, character bank, reference pictures
    core/library/     books and their order
    core/speech/      one interface, Gemini and Kokoro behind it, MP3 writing
    core/export/      one module per format over one shared document model
    core/update/      finding and installing a new version
    gui/              one window per module
    data/             models.toml, services.toml, languages.toml, settings.toml, prompts/
    tests/            mirrors core/, one file per module

Data files are TOML, read with `tomllib`. Settings are a dataclass, so a misspelt key is a type error
instead of a silent default.

**Interface text** leaves the code: one file per language in `locale/`, English included, looked up by
key. Not gettext, which keeps the English sentence in the code. The format must handle plurals for
every language; Project Fluent (`.ftl`) is the candidate, to be settled in its step.

## Tests

- `pytest`. One file per module; a test name states the behaviour. Shared objects are fixtures.
- **Golden files** hold the exact system prompt for every comic type, style and verbosity, and the
  exact request body per service. They are written before the first refactor and may change only in a
  commit that means to change them.
- A defect gets a failing test first.
- Tests call no network. Reading quality is measured separately (below): it costs money and varies.
- `ruff` and strict `mypy` must pass. Modules from before the refactor are listed as debt in
  `pyproject.toml`; a module leaves that list when its package is refactored and never returns.
- Tests call the code, they do not read it as text.

## Steps

Each step ends with all checks green, the documentation true again, and a push. Documentation is part of
the step: `CHANGELOG.md` for what changed, `README.md` for how to use and build the app, the manual in
the app for what a reader can do, this file for architecture, rules and what is done.

1. Tooling: `pyproject.toml` with ruff, mypy and pytest; one check command; the same in CI.
2. Safety net: golden files; a test that opens every window; behaviour tests instead of the ones that
   read source code; split `test_core.py` per module.
3. Settings and data files.
4. Prompts to data files.
5. Services: one request loop.
6. Reading: split `process_book`.
7. Interface text.
8. Windows: split `main_frame.py` and `settings_dialog.py`.
9. Speech, export and update.
10. Defects and improvements below, one commit each.

Done: 1.

## Defects

Measured on commit fce1cc1 by calling the app's own functions, unless noted.

1. Reference pictures are PNG but sent as `image/jpeg`. Claude answers 400, so a run with a character
   bank stops at the first saved picture (confirmed against the API, 18 December 2026).
2. With more than 12 characters the reference pictures sent are the first 12 in the bank, not the
   people on the current pages (30 characters: 0 of the 12 present were sent).
3. `find_character` merges "The man" with "The old man": a name whose words are a subset counts as
   the same person. Right for "Rick" and "Rick Grimes", wrong for descriptions.
4. A character who gets a name stays in the notes under the old description as well, because
   `notes_with_dropped_characters` puts it back.
5. In panel style a batch gets nothing of the previous page; only story style does.
6. Pages are shrunk to 1568 px whatever the model accepts. Tall webtoon strips become unreadable:
   800 x 12000 becomes 104 x 1567.
7. Transparent page images turn black, text included.
8. A reasoning model can spend the whole token allowance thinking and return nothing; only Gemini has a
   cap. No service is sent an effort setting.
9. Names from the reader's own instructions are used before the story reveals them: a spoiler.
10. Reported by a user: NVDA freezes briefly when the app opens or returns with Alt+Tab. Not reproduced.

## Reading quality

What matters, in this order: every word transcribed, the right speaker, the right person in the
description, nothing invented.

The probe of 18 December 2026: two public-domain pages (1954, two clearly different leads), 22 lines of
speech and thought whose speakers were written down beforehand, in greyscale. One extra question told
models apart best: an unknown woman watches the leads, and weaker models call her the heroine.

- A short prompt did at least as well as the app's long one for about half the cost (Claude Haiku 5.5:
  4 wrong speakers in 44 with the long prompt, 0 with the short one).
- More thinking is not better. Haiku and Sonnet were as good at low effort as at high; Haiku got worse
  at the highest settings.
- The best prompt and effort differ per model, so both belong in `data/models.toml`.
- These pages are easy. Choosing a model needs a harder set: a larger cast, crowded panels.

## Upstream

- `origin` is this fork, where `main` carries the refactor. `upstream` is the original project, and can
  take `main` whole through a pull request.
- Fetch `upstream` at the start of every step and merge what is new, so the two never drift apart.
- A small fix for upstream branches from `upstream/main`, in upstream's own style, one defect per pull
  request.
- Nothing is sent to upstream, no issue, comment or pull request, before the owner of this fork has
  approved its text.
