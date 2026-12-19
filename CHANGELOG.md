# Changelog

Notable changes to Accessible Manga Reader are listed below, newest first.

## Unreleased

Work in the fork aradix85/Accessible-Manga-Reader.

### Added

- `amr "The Comic.cbz" "The Comic.txt"` in a command prompt turns a comic into a text, web page, e-book, Word file, PDF
  or MP3 without opening the app.
- CBR and EPUB files can be imported, and other RAR and 7z archives.
- Pages can be left out of a book, such as adverts or what the writer says about the story at the end.
- A text is checked when it is there: the model lays it beside all the pictures and corrects it. Settings turns that
  off.
- Settings says what each model is good for, and can check that a model is able to see.
- Faster answers for more money with Gemini, OpenAI and Claude Opus 5.5, and slower ones for less with Gemini. The
  instructions that go with every request are paid once with Claude and OpenAI, and the log says how many tokens a run
  took.
- Fireworks and Together as endpoint presets, and API keys from environment variables such as `GEMINI_API_KEY`.
- The app can be translated: a folder in `locale/` per language.

### Changed

- A story reads like a novel: picture and words in one telling, without page or panel lines.
- A model gets every picture of a page cut out beside the page, and sharper pages. Import a book again to gain from it.
- New readers start with Gemini 4 Hydrogen, or Sonnet 5.5 at Claude. A model you chose that has a newer one for the same
  price or less is replaced by that.
- API keys move to the Windows Credential Manager. Older versions do not find them there.

### Fixed

**Updates**

- The app opens again after an update, the zip version too, and an update is only installed when it is the file that was
  published.

**Reading by a model**

- A strip to scroll through goes in pieces, so a model sees more than a thread.
- Pages are saved as soon as they come back, and keep their old text until a new one is there.
- Long pages are no longer cut off, what a model thinks never ends up in the text, and what people say is always on a
  line of its own.
- Every service is asked again when it is overloaded, and a key without credit makes way for the next.
- Claude reads books with a character bank.
- Photographed, transparent and 16-bit pages come out right.
- The model lists of Together and Fireworks show only what can be used there.

**Character bank**

- Names in every script are recognised, nobody is listed twice, and "the man" and "the old man" are two people.
- Renaming a series keeps its pictures and books. A picture you remove is gone from disk.

**Reader and library**

- The reader opens where it was closed and stays at the same line when pages were read again.
- Returning to a large library no longer makes the screen reader stand still.
- A web page and the answers to your questions are read in the voice of their own language.
- Closing the reader or the app no longer breaks off work without asking.
- A book that cannot be read is left alone instead of saved as an empty one.

**Sound**

- A recording is kept when it breaks off, or when the older file is open in a player.
- Kokoro no longer says "en" and "fr" around foreign words, and no longer offers Japanese, which it could not read.

**Settings and log**

- The log keeps every API key out.
- A mistake in the app is told and logged, instead of a button that seems to do nothing.

### Development

- `python check.py` runs every check, also on GitHub. The packaged app tests itself: `--self-test=report.json`.
- The code is in small modules, with models, prompts and sentences as data. `quality/` measures how well a model reads.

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
