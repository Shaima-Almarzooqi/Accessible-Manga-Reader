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
same by hand for an experiment. Building with PyInstaller happens in `.github/workflows`; `data/`
goes along whole; a new folder must be added there with `--add-data`, or the packaged app misses it. The build
lets the packaged app test itself (`self_test.py`): a library that PyInstaller can overlook is loaded there.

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

Now: `core` and `gui` are cleanly separated, but inside them the largest units
do too much: `process_book` is about 400 lines and `main_frame.py` 1,340. About 760 sentences of text sit in 30 files, settings are read
by string key in about 100 places, and almost nothing has type hints.

Target, one package per capability:

    core/config.py         who the app is, where its files are          done
    core/app_settings.py   what the reader chose, typed                 done
    core/data.py           reads data/                                  done
    core/languages.py      language tags and reading direction          done
    core/services/    catalog (services and models), api_keys, errors   done
                      client: ServiceClient, the one request loop; gemini, anthropic and
                      openai each write a request and read an answer in their protocol
                      rotation: several keys as one; connect: from settings to a client
    core/prompts/     build a request, read an answer, repair labels    done
    core/reading/     the run over a book: batches, page images, character bank, reference pictures
    core/library/     books and their order
    core/speech/      one interface, Gemini and Kokoro behind it, MP3 writing
    core/export/      one module per format over one shared document model
    core/update/      finding and installing a new version
    gui/              one window per module
    data/             services.toml, models.toml, languages.toml, prompts/   done
    tests/            mirrors core/, one file per module
    quality/          measures reading quality, not shipped

Data files are TOML, read with `tomllib`; the rules an entry has to keep are in `tests/test_catalog.py`.
A new service that speaks a known protocol is an entry in `services.toml` and one in `models.toml`, plus its
two settings in `app_settings.py`.
Settings are a `TypedDict`: the same dictionary as in the file, but a misspelt key is a type error instead
of a silent default. Their default values stay in `app_settings.py`, one place for name, type and value.

Prompts are text files in `data/prompts/`, sent as they stand with the names in braces filled in. A line
that starts with `#` is not sent: it says which mistake of a model the rule below it is there for. Write
that down with every rule you add, and read it before you remove one. To change a prompt: edit the file,
run `python -m tests.test_golden`, and read the difference in `tests/golden/`.

**Interface text** leaves the code: one file per language in `locale/`, English included, looked up by
key. Not gettext, which keeps the English sentence in the code. The format must handle plurals for
every language; Project Fluent (`.ftl`) is the candidate, to be settled in its step.

## Tests

- `pytest`. One file per module; a test name states the behaviour. Shared objects are fixtures.
- **Golden files** hold the exact system prompt for every comic type, style and verbosity, and the
  exact request body per service. They are written before the first refactor and may change only in a
  commit that means to change them.
- A defect gets a failing test first.
- Tests call no network. `tests/internet.py` and the `internet` fixture stand in for it: a test goes through
  the whole client and sees what was asked, how long was waited and what the reader is told. Reading quality is measured separately, in `quality/`: it costs money and varies.
- `ruff` and strict `mypy` must pass. Modules from before the refactor are listed as debt in
  `pyproject.toml`; a module leaves that list when its package is refactored and never returns.
- Tests call the code, they do not read it as text.
- `tests/test_windows.py` opens every window unseen and checks that each control has a name to read out and
  that Enter, Space and Escape reach a button. A new window fails there until it is added.
- No test may put a window on the screen: `conftest.py` makes it fail at once, because it would wait forever
  and take the focus of whoever is working. Use the `questions` fixture for message boxes.
- A new test is tried once against broken code, to see that it notices.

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
10. The defects that remain, then the improvements, one commit each.

Done: 1 to 5.

## Defects

Found by reading the code of commit fce1cc1 and calling its own functions on 18 December 2026. Each gets a
failing test, then its fix, in the step that touches that part or in step 10. A number that is missing has
been fixed; `CHANGELOG.md` says how.

Who is who:

1. Reference pictures are PNG but sent as `image/jpeg`. Claude answers 400 (confirmed against the API), so
   a run with a character bank stops at the first saved picture. `capture.crop_from_page`, and `_part` in
   each protocol of `core/services`.
2. With more than 12 characters the pictures sent are the first 12 in the bank, not the people on these
   pages (30 characters: 0 of the 12 present were sent). `series.pictures_for_prompt`.
3. "The man" and "The old man" become one person: a name whose words are a subset counts as the same.
   Right for "Rick" and "Rick Grimes", wrong for descriptions. `series.find_character`.
4. A character who gets a name stays in the notes under the old description too, because
   `series.notes_with_dropped_characters` puts it back.
5. In panel style a request carries nothing of the previous page; only story style does. A scene that
   crosses a request loses who was talking. `processor.previous_ending`.
6. The model that mixes people up also picks their reference picture. Nobody checks it and
   `capture.store` never replaces it, so one mistake is repeated through a whole series.
7. The prompt tells the model to use names from the reader's own instructions before the story reveals
   them: a spoiler. `data/prompts/panel.txt`, CHARACTER CONSISTENCY.

Pages:

8. Every page is shrunk to 1568 px and saved again as JPEG, whatever the model accepts. A double page keeps
   39% of its size, and a webtoon strip of 800 x 12000 becomes 104 x 1567: unreadable. `extract`.
9. A page image with a transparent background turns black, lettering included. `extract`.
10. The western prompt says such comics are usually in full colour; many are not.
    `data/prompts/comic_types.toml`.

Services:

11. Only Gemini has a cap on reasoning. Elsewhere a reasoning model can spend the whole allowance thinking
    and return nothing; GLM-5.3-Flash did so in 9 of 9 runs on a hard page with four times the app's
    allowance.
13. A model that cannot see is left out of the list only when its service says so, and Together does not.
    GLM-5.3 answers politely that it sees no image; the app reports that pages "could not be parsed".
14. An answer that does not parse is dropped without keeping it or saying why. `processor`, `ValueError`.

The app itself:

15. An update is checked by size only, then installed with administrator rights. GitHub publishes a SHA-256
    for every asset: check that. `install.download`, `updates`.
16. API keys entered in Settings are stored as plain text in `settings.json`. A desktop app should hand them
    to the Windows Credential Manager (`keyring` does that). Keys in environment variables already work, see
    `core/services/api_keys.py`, the one place that decides which keys a service can use.
17. The updater's address is upstream's, so a build of this fork would "update" itself to upstream.
18. Dependencies have lower bounds only, so two builds of one commit can differ.
19. The text field in the reader and in the contact window has no name; NVDA says only that it is a field.
    `NAMELESS_SO_FAR` in `tests/test_windows.py`.
20. Reported by a user: NVDA freezes briefly when the app opens or returns with Alt+Tab. Not reproduced. The
    first suspects are loading every book's scripts to fill the library list, and one rich edit control
    holding the whole book.

Prompts:

21. The rules for balloons tell the model to "use the <THINKING> form". Only the panel prompt explains that
    form; the story prompt and the one for questions get the same rules without it. An expected failure in
    `tests/test_prompt_build.py`.

## Improvements

In order of expected gain for a reader; each is judged with the quality run before and after.

1. **A cast list per book**, entered by the reader or kept in the character bank: looks first, the name only
   once the story gives it, no plot. The largest gain we measured: Claude Haiku 5.5 went from 58% to 93% of
   speakers right, the same as the best model at a quarter of its price.
2. **Recommend what we measured.** Ship a tested choice of model, prompt and effort per service in
   `data/models.toml`, so that a new reader gets good results without choosing anything.
3. **A short prompt.** Ours has 135 words instead of 3,034 and scored at least as well for about half the
   cost. Prompt and effort belong to the model, since what works differs per model. Ours still uses a name
   before the panel that reveals it; that has to go first (defect 7).
4. **A second look.** After a scene, ask who speaks in each line again with the whole scene in view, and mark
   lines where the two answers differ. Today a reader cannot hear what is uncertain.
5. **Count what came back.** Compare panels and balloons with the page before accepting a script.
6. **Send the original.** The file's own image when it fits the model's limits; otherwise the largest size it
   accepts, a long strip in overlapping pieces, small panels enlarged.
7. **Test this model** in Settings: send a picture with a known word and say whether the model can see.
8. **Pay less.** Prompt caching for the fixed part, batch requests for whole books, and show what a book cost.
9. **Structured answers** (JSON by schema) where a service supports it, instead of parsing labels from text.
   `core/prompts/labels.py` would go.
10. **Choose pages** before the first processing, to skip adverts and an author's notes that spoil later parts.
11. **EPUB as input**, since shops sell comics as EPUB; together with CBR, only if readers ask.
12. More services in the list of known addresses, with the name of their key variable: data only.

## Reading quality

`quality/` holds test books with their known lines, the run and the score; `quality/README.md` is the
report: method, the exact models, results. Run it before and after a change to prompts, page images or
recommended models, and update the report. What counts, in this order: every word transcribed, the right
speaker, the right person in the description, nothing invented.

Measured on 18 December 2026 with Claude Haiku 5.5 and Sonnet 5.5 from Anthropic, and from Together
DeepSeek V4.1 Flash, Muse Spark, Muse Glimmer, Kimi K3.1 Pro, GLM-5.3-Flash, Inkling 2 Small, glimpse 1.0,
Hy4, MiniMax M3.1 Flash, Nemotron 3.5 Super VL, Step 5 and Qwen3.5 9B. Not Gemini or OpenAI. What it taught:

- Copying the words is solved; knowing who speaks is not. Without help the best model got 70% on a hard
  page, most about half.
- With a cast list Haiku 5.5 (medium effort) and DeepSeek V4.1 Flash (default) both reach 93%.
- An easy page proves nothing: GLM-5.3-Flash did well on one and worst on the other.
- More thinking helps some models and ruins others.
- Upstream measured 28% without notes, 50% with notes and 70% with pictures, on one volume; the model is
  not named.

## Upstream

- `origin` is this fork, where `main` carries the refactor. `upstream` is the original project, and can
  take `main` whole through a pull request.
- Fetch `upstream` at the start of every step and merge what is new, so the two never drift apart.
- A small fix for upstream branches from `upstream/main`, in upstream's own style, one defect per pull
  request.
- Nothing is sent to upstream, no issue, comment or pull request, before the owner of this fork has
  approved its text.
