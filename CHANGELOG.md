# Changelog

Notable changes to Accessible Manga Reader are listed below, newest first.

## Unreleased

Work in the fork aradix85/Accessible-Manga-Reader.

### Added

- API keys can stay in environment variables, such as `GEMINI_API_KEY` or `ANTHROPIC_API_KEY`. The app uses
  the variable when no key is saved for the service, and the key list in Settings says so.
- Together is one of the endpoint presets.

### Changed

- The app can be translated without touching the code: every sentence is in `locale/en/`. A folder for another
  language is used when Windows speaks that language. `README.md` says how.
- API keys entered in Settings are kept in the Windows Credential Manager instead of readable in the settings
  file. Keys that are in the file move there the first time this version starts. After that an older version
  no longer finds them.

### Fixed

- Claude reads books with a character bank. The reference pictures were sent under a false name, and Claude
  refuses a request for that, so a run stopped at the first picture that was saved.
- Closing Settings with an empty library no longer says to select a book first. Every new reader met this,
  since Settings is where the API key goes.
- Refresh model list works for a service that answers with a bare list, as Together does. Models that draw,
  speak or sort are left out when the service says so, and so are models that take no images.
- Every service is treated alike when something goes wrong. An overloaded service and an empty answer are
  asked again everywhere; before, that depended on the service, so a run could stop where another went on.
- When a model answers with something else than a script, such as that it sees no image, the reader hears what
  it said. The whole answer is in the detailed log. Before, such pages "could not be parsed".
- The character bank knows people by name in every script. A name without Latin letters, such as an Arabic or
  Japanese one, was added again after every request, with another paid request for pictures each time.
- "The man" and "the old man" stay two people, and so do the Governor and the Governor's daughter. Only a real
  name is recognised by a part of it.
- Renaming a series in Settings keeps its reference pictures and its books. The pictures were deleted and the
  books went on looking for the old name. A name that another series has is refused instead of replacing it.
- In a series with more than twelve people, the reference pictures of whoever was on the last pages go along.
  Those of the first twelve in the bank went, whoever the scene was about.
- Somebody whose name comes out is no longer also kept in the notes under the old description.
- The words a model chose for its labels are used when it separates them with an Arabic or Japanese comma.
- A file name with a long number in it no longer hangs the app: 24 digits took 3 seconds, and every one more
  twice as long.
- Pages are saved as soon as they come back. Before, stopping while a missing page or reference pictures were
  being asked for threw away a batch that was already paid for.
- The pause between requests is kept after an answer that could not be read, since the service counts that
  request too.
- Messages name the service they are about. One of your own was always called OpenAI, with advice about
  buying credit there.

### Development

- `python check.py` runs every check: layout and lint with ruff, types with mypy, tests with pytest. It
  replaces `run_tests.py` and also runs on GitHub for every push and pull request.
- Development tools are pinned in `requirements-dev.txt`; their settings are in `pyproject.toml`.
- The tests no longer read or write the reader's own books and settings.
- The tests are split per module, and every window is opened and checked for names and working keys. No test
  can put a window on the screen.
- Services, models and languages are data files in `data/` instead of code. Adding a model is one line there.
- The prompts are text files in `data/prompts/`, with the reason for a rule beside it. Models still get the
  same text, word for word.
- Reading a book was one function of 400 lines. It is a package now, `core/reading`, with a module for the run,
  the batches, the character bank and the reference pictures. The bank itself is `core/series`.
- The three service clients are one, with a small part per protocol. A service that speaks a known protocol is
  data: its name, address and the names of its models.
- `quality/` measures how well a model reads a comic, on public-domain pages with known answers.
  `quality/README.md` reports which models we tried and how they did.
- The packaged app tests itself with `--self-test=report.json`, starting included. The build runs it, and a
  reader whose copy misbehaves can send the report.
- Golden files hold what the app sends to a model, word for word, so a refactor cannot change it unnoticed.
- All code has one layout, made by ruff.
- `CLAUDE.md` describes the architecture, the rules and the steps of the refactor.

## 1.1.0

### Added

- The app has its own icon in Explorer, the taskbar, shortcuts and its
  windows.
- Each book can use panel-by-panel descriptions or continuous story
  narration. A partly processed book keeps its current style unless the
  reader chooses to read it again from page one in the other style.
- Reading options opens before processing and keeps the book's script style,
  series, character bank choice and AI instructions together. It is also in
  the Book menu and can be switched off in Settings.
- A series remembers its script style, character bank choice and AI
  instructions, so the next book in the series opens with them already set.
- The Settings model list marks Gemini 3.6 Flash as recommended.
- Settings lists each saved API key by position and its last four characters.
  Add a key places a new key at the end; Edit the selected key and Remove the
  selected key manage existing entries.
- Settings has a How many keys are saved button that reports the number of
  API keys held for each service. Test these keys reports which keys the
  service accepts.
- Books can be marked as finished reading with Ctrl+M. A marked book shows
  "finished" and its page count in the library.
- New Claude and ChatGPT models are available.
- Character banks share names, descriptions, and reference pictures between
  books in a series. The bank fills while the app reads a book: characters
  named in each batch are saved, and reference pictures are cut from the
  pages that follow. The first book in a series uses the bank as it grows,
  and the processing log says whether the bank is being used.
- Use Character bank for this series in the Book menu to assign a book. Use
  the Character bank tab in Settings to manage series, characters, pictures,
  and the books assigned to each series.
- Settings has Save a detailed log, which records what the app does while
  processing, reading aloud, exporting and managing books, for working out
  why something failed. It is off until it is turned on, and API keys are
  never written to it.

### Changed

- Audio export now uses Gemini 3.8 voice models. A saved older voice model is
  moved to the new default automatically.
- Gemini processing uses 3.6 Flash by default. A saved model is kept.
- Gemini 3.7 Flash and 3.5 Flash are no longer listed. Google routes both
  to 3.8 Flash and 3.6 Flash, and a saved choice is moved to match.
- Claude processing uses Haiku 5.5 by default, and ChatGPT processing
  uses GPT-6.1 Terra. A saved model is kept.
- Claude Sonnet 5 is no longer listed. A saved choice moves to Haiku 5.5.
- Claude Haiku 4.5 is no longer listed. A saved choice moves to
  Haiku 5.5.
- A service can hold any number of API keys.
- The service list shows service names without repeating what each service
  offers.
- Scripts transcribe page text as printed, preserve its capitalisation, and
  put each speech bubble on its own line.
- Audio export reports a voice model an API key cannot use instead of a
  daily limit that will reset.
- Audio export moves to the next API key when one is rejected.
- Show one page at a time in the processing window is now Alt+P, so it no
  longer shares a key with Output language.
- The AI instructions box is part of Reading options and accepts any
  instruction for that book. Character names are kept in the character bank.

### Fixed

- Removing a book from the library keeps your place in the list, instead
  of moving to the first book.
- A Claude or ChatGPT batch that reaches its token allowance is reported
  instead of saving an incomplete script.
- A rate-limited API key is returned immediately, so every service tries the
  next key without waiting.
- Settings describes API key quotas as shared per project. Keys from separate
  projects add capacity even when they belong to the same account.
- Settings asks for an endpoint URL only when that service has API keys saved,
  so an unused service can be cleared.
- A model that an API key cannot use is reported as unavailable instead of as
  a daily quota that will reset, without trying it on every saved key.
- Refresh model list orders models by version number, so a version such
  as 3.10 appears above 3.9.
- Scripts use the selected output language throughout, including labels for
  narration, sound effects, visible text, and thoughts. Label wording and
  character name spellings remain consistent across the book.
- Placeholder names such as `<SFX>` no longer appear in place of words from
  the selected language. A partly processed book corrects its saved labels on
  the next batch.
- A character that the AI stops mentioning stays in the character notes, so
  the cast a book has met is not lost as the book grows.
- A batch that arrives just after processing is cancelled is saved instead
  of being discarded.
- Processing no longer stops with an empty-response error on some Gemini
  models or at larger page counts. Max tokens applies to the script alone
  rather than being shared with the model's own reasoning, and reaching the
  limit is reported as a token limit.

## 1.0.0

### Added

- Per-machine installers for x64 and ARM64. The installer uses the folder
  build, installs in Program Files, creates shortcuts, and requests
  administrator permission.
- In-app installation of updates for installed and writable folder copies.
  Downloads are verified for size before use. Folder updates are staged and
  swapped after the app closes, with rollback if the swap fails.
- Original (same as the comic) output language. In this mode, comic text is
  transcribed without translation and exports do not assign a language.
- MP3 export for a full book or page range.
- Offline Kokoro speech with 54 voices across nine language and locale groups.
  Model files are downloaded and verified on first use.
- Gemini speech with selectable voice models, voice samples, pacing, retries,
  and API-key rotation.
- A separate audio progress window with cancellation and optional saving of
  completed audio.

### Changed

- Releases provide a ZIP and installer for each architecture. The standalone
  one-file executable is no longer distributed.
- Audio progress is reported as a percentage.
- Per-minute rate limits move immediately to the next API key. The client waits
  only after every configured key is limited. Daily quota errors still rotate
  immediately.
- Removed retired Gemini models. The default is `gemini-3.6-flash`, and saved
  retired models are migrated to current replacements.
- First page and last page use Alt+F and Alt+L. Ctrl+Home and Ctrl+End remain
  available to the text control.
- Audio exports preserve the book's page numbering when a page range is used.
- Audio settings describe the supported language coverage for Kokoro and
  Gemini.

### Fixed

- Empty successful API responses are retried with backoff. Content blocks are
  still reported without retrying.
- Keyboard focus returns to the selected voice after a sample starts.

## 0.20.0

### Added

- Export menu for text, HTML, EPUB, Word, and tagged PDF.
- Page and panel headings in EPUB, Word, and PDF exports.

### Changed

- Text and HTML export commands moved to the Export menu. Ctrl+E and
  Ctrl+Shift+E remain available.

### Fixed

- Arrow keys work correctly in the Reprocess pages and Ask about this page
  option groups.

## 0.19.0

### Added

- Reading from the processing window while completed pages continue to load.
- First and Last navigation commands and buttons.
- A folder-based ZIP build alongside the single-file executable.
- A setting to show converted pages individually or as one continuous list.

### Changed

- Updated Anthropic model suggestions and defaults.
- Page headings no longer contain decorative equals signs.
- Previous and Next move focus to the reader text.
- The library identifies the book currently being processed.
- Only one book can be processed at a time. Operations that conflict with the
  active job are blocked.

## 0.18.0

### Added

- Import more pages from the reader for books created from image files.

### Changed

- Output language now applies to descriptions, dialogue, speaker names, sound
  effects, captions, thoughts, and character notes.
- Page analysis now maps panel layout before writing the script and follows the
  reading direction of the selected comic type.
- Prompt rules require panel-by-panel output and prohibit model commentary and
  unsupported headings.

## 0.17.0

### Added

- Reprocess the current page, a page range, or the full book. Partial
  reprocessing keeps existing character notes.

## 0.16.0

### Added

- Read now button in the processing window, including after a cancelled run
  with completed pages.

### Changed

- Speaker attribution follows speech-bubble tails and comic-specific dialogue
  conventions.
- Page questions use the same attribution rules.

## 0.15.0

### Added

- Ask about a page, including surrounding-page context, follow-up questions,
  cancellation, structured headings, and answer copying.
- Updated Gemini model suggestions and model-list refresh support.

## 0.14.0

### Added

- Setting to skip the book-instructions prompt before processing.
- Save and Save and reprocess commands for book instructions.

### Changed

- Error messages include plain-language causes and recovery steps.
- Updated default and suggested models.
- Suggested model lists include only models that support images.

## 0.13.0

### Added

- Comic type setting for manga, manhwa or manhua, webtoons, and Western comics.
- Separate custom instructions for each comic type.

### Changed

- Descriptions associate text with the relevant character, object, or event.
- Structured graphics are described in reading order.
- The prompt does not add or remove honorifics.

## 0.12.0

### Changed

- PDF import is supported on Windows ARM64 builds.

## 0.11.1

### Fixed

- HTML view content displays correctly on affected systems.
- Tab and arrow-key behaviour in HTML view matches the rest of the app.

## 0.11.0

### Added

- Built-in user manual.
- Optional update checks and beta-version filtering.
- Ctrl+L shortcut for panel labels.
- Help links for the project, issue tracker, and developer contact.

### Fixed

- HTML view announces the book title without internal display terminology.

## 0.10.1

### Changed

- HTML view uses the lighter built-in display engine.
- Model refresh lists only models that support images.

### Fixed

- Packaged and source builds use the same HTML display engine.

## 0.10.0

### Added

- Structured HTML view and HTML export.
- Option to hide panel labels and read each page as continuous text.
- Free up space command for removing stored images from processed books.

### Changed

- Improved right-to-left panel, bubble, and text ordering.
- Prompt requires every panel and visible text element to be included.

## 0.9.0

- First public release.
