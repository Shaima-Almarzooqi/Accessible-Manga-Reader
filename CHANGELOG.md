# Changelog

Notable changes to Accessible Manga Reader are listed below, newest first.

## Unreleased

Work in the fork aradix85/Accessible-Manga-Reader.

### Added

- API keys can come from environment variables, such as `GEMINI_API_KEY`.
- The app can be translated: a folder in `locale/` per language.
- Fireworks and Together as endpoint presets.
- Settings says whether new books are told panel by panel or as a story. Each book and series can differ.
- A story is checked when it is told: the model lays the whole text beside all the pictures and corrects what is
  wrong, such as words that went to somebody else. Only models that were tried do it, such as Gemini 4 Hydrogen,
  Claude and Kimi; Settings turns it off.
- The list of models says what each is good for, and Fireworks and Together offer those that were tried there.
- Pages can be left out of a book, in Reading options: adverts, or what the writer says about the story at the end.
- Settings can check that a model is able to see. One that is not may make up a whole comic.
- Faster answers for about twice the price, in Settings: with Gemini, OpenAI and Claude Opus 5.5.
- From a command prompt: `amr "The Comic.cbz" "The Comic.txt"` turns a comic into a text, web page, e-book, Word file,
  PDF or MP3 without opening the app.

### Changed

- The story style reads like a novel. Picture and words come together in one telling, with the mood of the drawings,
  and no page or panel lines in between.
- A model gets every picture of a page cut out, beside the page itself. It sees better who speaks and what people
  hold, also where they are drawn very small. With Gemini, Claude, OpenAI, and the models at OpenRouter, Fireworks
  and Together that were tried.
- Pages are kept up to 2,576 pixels instead of 1,568, so a model sees more of what is drawn small. A strip to
  scroll through stays up to 1,200 pixels wide instead of shrinking to a thread. Import a book again to gain from it.
- New readers start with Gemini 4 Hydrogen, or at Claude with Sonnet 5.5, after a test of over forty models on three
  comics. At OpenRouter too, because the free models there are often full.
- A model you chose that has a newer one for the same price or less is replaced by that: Gemini Flash by Gemini 4
  Hydrogen, Claude Sonnet 5 by Sonnet 5.5, Opus 5 and Fable 5 by Opus 5.5, and older GPT models by GPT-6.1 Terra,
  GPT-6.2 Sol or GPT-6 Luna. Any other choice stays.
- API keys move from the settings file to the Windows Credential Manager. Older versions do not find them there.
- Some Alt letters, so that each does one thing in its window.

### Fixed

- An update is only installed when it is the file that was published: its SHA-256 is compared with GitHub's.
- The zip version updates itself when it was opened from Explorer, on a busy computer, and in a folder with letters
  such as é in its path. Before, it closed and came back as the old version, or not at all.
- The installed app opens again after an update, as it says. It did not. Files of the version before no longer stay
  behind.
- Closing the reader no longer breaks off the processing or the recording that was started from it.
- Closing the app asks before it breaks off a recording. Before, that went on to the end without a window.
- The download of the Kokoro voices can be followed in a log. A missing key or an empty page range is told before the
  audio window closes, so what you chose is not lost.
- A recording no longer says that it has time to go when all pages were read.
- A recording is not lost when it breaks off, or when the older file is open in a player.
- Kokoro no longer says "en" and "fr" around an English word or name in another language.
- Kokoro no longer offers Japanese: it said "Chinese letter" for every kanji. Gemini speaks it. For a book in a
  language that Kokoro does not speak, the app asks before it records.
- Refresh model list shows only what you can use at Together, 24 models instead of 176, and only models that can see at
  Fireworks.
- A model that nobody tried gets room to think when it needs that, instead of answering nothing.
- A picture that you take out of a character bank is deleted from disk too.
- A build looks for updates in the project where it was made.
- The log keeps every API key out. Those of Fireworks, Together and Nebius could end up in it.
- The answers to your questions about a page are read in the voice of their language, not always in English.
- A strip to scroll through goes in pieces to every model, and a model that takes few images gets no more than that.
- The library is read from disk once, and not again at every return to it. With 200 large books the app, and the screen
  reader with it, stood still for over a tenth of a second each time, or longer on a slow disk.
- The length of a recording is guessed well for Chinese, Japanese and Korean too.
- The web page in the reader is read in the voice of the book's language, not always in English. Files of a comic that
  is kept in its own language no longer say that they are English.
- A PDF export leaves no copy of the book in the folder for temporary files.
- Claude reads books with a character bank.
- The bank recognises names in every script; Arabic and Japanese names were added again after every request.
- "The man" and "the old man" are no longer one person.
- Somebody whose name comes out is no longer listed twice.
- In a big cast, the reference pictures of whoever was on the last pages are sent.
- Renaming a series keeps its pictures and books.
- Pages are saved as soon as they come back.
- Every service is asked again when it is overloaded or answers nothing.
- Models have room to think on top of what they write, so long pages are not cut off. Gemini is no longer held to
  1,024 tokens of it. Open models that were tried think as hard as is good for them; GLM-5.3-Flash wrote nothing.
- A key whose credit is gone makes way for the next one, with every service.
- What a model thinks never ends up in the text, also not with a server that sends it along.
- The pause between requests also follows an answer that could not be read.
- A mistake in the app itself is told and logged; before, the button seemed to do nothing.
- OK in Settings brings the page with a wrong number to the front.
- The email address in the contact window and the text in the reader have a name.
- A reader that was open while a key was added in Settings no longer wipes that key.
- The reader opens at the panel where it was closed, and remembers the view that was chosen.
- When pages were read again, the reader stays at the same line.
- An emoji in the text no longer shifts the pages after it.
- A story that is read again as a whole stays a story.
- Pages that are read again keep their old text until the new one is there, also when the run fails.
- An import that fails leaves nothing behind, and can be tried again. A folder without images is no book.
- A transparent page gets a white background instead of a black one.
- A photographed page stands upright, a scan with 16 bits of grey no longer turns white, and thin coloured lines stay
  sharp.
- A book that is renamed while it is read keeps its new name.
- A reader of a book that was deleted can be closed.
- A book whose file cannot be read is left out of the list and left alone, instead of saved as an empty one.
- Without an API key, reading pages again from the reader no longer wipes them.
- When a book is done, Enter presses the button you are on instead of always opening the reader.
- What you type while waiting for an answer to a question stays, and copying an answer says so.
- The character bank of a series stays closed while one of its books is read; what was typed there was lost.
- Nobody in a character bank can get the name of somebody else there.
- A picture put in front in a character bank stays there when more are added.
- Changing the reading options of a book asks them once, and does not start reading a book that was never read.
- When a model answers with something else than a script, you hear what it said.
- Messages name the right service; one of your own was called OpenAI.
- Refresh model list works with Together, and leaves out models that say they cannot see.
- Closing Settings with an empty library no longer asks to select a book.
- A long number in a file name no longer hangs the app.

### Development

- `python check.py` runs every check, also on GitHub.
- `core/services`, `core/prompts`, `core/reading` and `core/series` replace the largest modules.
- Models, services, languages and prompts are in `data/`, sentences in `locale/`.
- The packaged app tests itself: `--self-test=report.json`.
- `quality/` measures how well a model reads a comic.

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
