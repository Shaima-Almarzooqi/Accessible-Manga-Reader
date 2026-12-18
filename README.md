# Accessible Manga Reader

Accessible Manga Reader converts comics into text that can be read with a screen reader. It supports manga, manhwa, manhua, webtoons, and Western comics.

The app sends page images to a supported AI service. It can produce a panel-by-panel description or continuous story narration. Both styles include the comic's dialogue, captions, sound effects, and relevant visual details, following the reading order selected in Settings.

## Install

Download the files for your processor from the [latest release](../../releases):

- **`AccessibleMangaReader-<arch>-setup.exe`** installs the app in Program Files, creates shortcuts, and supports in-app updates. Installation and updates require administrator permission.
- **`AccessibleMangaReader-<arch>.zip`** is the portable folder version. Extract the ZIP and run the executable inside. It can update itself if its folder is writable.

Use `x64` for most Windows computers. Use `arm64` for Windows on ARM devices, including Snapdragon-based computers.

Windows SmartScreen may warn that the app is unrecognised because it is not code-signed. Select **More info**, then **Run anyway**, if you downloaded it from this repository.

Books, settings, API keys, and downloaded voices are stored separately from the program files. Updating or uninstalling the app does not remove them; to remove a key, select it in Settings and choose **Remove the selected key**.

## Get an API key

The app needs access to an AI service. Gemini is the default provider.

To create a Gemini key:

1. Go to [Google AI Studio](https://aistudio.google.com) and sign in.
2. Select **Get API key**, then **Create API key**.
3. Choose a Google Cloud project. Create a project if you do not already have one.
4. Copy the key.
5. In Accessible Manga Reader, press Alt+S, choose Gemini, select **Add a key**, and paste the key.

### Or keep your keys in environment variables

If you already keep API keys in environment variables, you do not have to enter them. The app uses the variable of the service you choose when no key is saved for it in Settings:

- Gemini: `GEMINI_API_KEY`
- Claude: `ANTHROPIC_API_KEY`
- ChatGPT: `OPENAI_API_KEY`
- OpenRouter: `OPENROUTER_API_KEY`
- Other OpenAI-compatible service: `TOGETHER_API_KEY`, `GROQ_API_KEY`, or `MISTRAL_API_KEY` for those services, and `CUSTOM_API_KEY` for any other address.

To set one in Windows, open the Start menu, type "environment variables", and choose **Edit environment variables for your account**. Select **New**, enter the name above and your key, and select OK. Then start the app again: it reads the variables when it starts.

The key list in Settings shows which variable is used, with the last four characters of the key. A key saved in Settings goes before the variable. The app never copies a key from the environment into its own files.

Gemini usage limits are applied per Google Cloud project. Extra keys increase the available allowance only when each key belongs to a different project.

Anthropic and OpenAI API keys require prepaid API credit. ChatGPT Plus and Claude Pro or Max subscriptions do not include API usage. OpenRouter offers some free models, but only models that accept images can process comics. Use **Refresh model list** in Settings to list compatible models for your account.

The built-in manual, available from the Help menu or with F1, includes setup instructions for each provider.

## Add and process a book

Use the File menu to import:

- **Archive or PDF** (Ctrl+O): CBZ, ZIP, or PDF.
- **Image files** (Ctrl+I): selected page images, ordered by filename.
- **Folder of images** (Ctrl+Shift+I): all supported images in a folder.

You can select one or more archives, PDFs, or folders at a time. Each is imported as a separate book, which is useful when a series has one chapter per file or folder. For multiple imports, the app reports the result once at the end, skips books already in the library, and continues if one item fails.

Books are listed alphabetically until you reorder them. Use Ctrl+, to move a selected book up and Ctrl+. to move it down. These commands are also in the Book menu and the book's context menu. The app remembers the order. Once you reorder the library, newly imported books go to the bottom.

Press Ctrl+M, or use the Book or context menu, to mark a selected book as finished reading. The mark is shown in the book's library line and can be cleared with the same command.

Select the book and press Alt+P to process it. Before a book is processed for the first time, **Reading options** opens with its script style, series, character bank choice, and optional instructions for the AI. The same window is available as **Reading options for this book** in the Book menu.

**Panel-by-panel description** presents each panel separately. **Continuous story narration** joins the action, dialogue, thoughts, captions, sound effects, and visible text into natural prose. Both styles follow the selected comic type's reading order and layout rules. The style belongs to the book, so different books can use different styles.

Changing the style of a book that already has processed pages means reading it again from page one, and the app asks before clearing its text. This requires all of the book's stored page images. A series remembers its script style, character bank choice, and AI instructions, so the next book in that series opens with the same choices. You can change them for an individual book.

To process a new book without opening this window, clear **Show reading options before processing a book** on the General tab in Settings. Reading options remains available from the Book menu.

Pages are processed in batches. The app saves each completed batch, so a cancelled or interrupted job can continue later. A partially processed book can be read while the remaining pages are processed.

After processing, choose **Read now**, press Enter on the book in the library, or press Alt+R.

## Character bank

A character bank stores names, descriptions, and reference pictures for a series. A book must belong to a series and have **Use and update the character bank** selected in its Reading options. This helps the AI keep names consistent and tell recurring characters apart.

The bank fills while the book is processed. Characters named by the AI in each batch are saved to the series, and the app cuts reference pictures from the book's following pages. This means the first book in a series can use the bank that it is filling.

When processing starts, the progress log names the series being used. For each request, it reports how many saved characters and reference pictures were sent. It also reports whether the app saved a new reference picture.

To assign or change a series later, open **Reading options for this book** from the Book menu. **Character bank for this series** in the same menu opens the selected series so you can review its characters.

To manage all banks, open **Settings**, then select the **Character bank** tab:

1. Select a series. You can also add, rename, or remove a series here.
2. Select **Characters in the selected series** to add, edit, or remove characters. A name you enter is used in scripts for books in that series.
3. Select a character, then open **Pictures of the selected character** to add or remove reference pictures. Each picture has a short description that a screen reader can read. The first picture in the list is the one sent to the AI; select another picture and use **Move up** to make it first.
4. Select **Books in the selected series** to change which books use the bank. Tick a book to add it or clear the tick to remove it. A book already assigned elsewhere shows the other series name.

For a book already assigned to a series, the app tries to create a reference picture when it processes a known character that has no picture. Pictures stay on this computer. A processing request includes no more than one picture per character and 12 pictures in total. Character information and pictures use some of the API allowance.

## Reading modes

The View menu provides three modes:

- **Entire book** shows the processed book as one document.
- **One page at a time** shows one page and its position in the book.
- **One panel at a time** shows one panel and its page, panel number, and position.

**Show panel labels** controls whether labels such as “Panel 2 (top right)” are displayed in panel-by-panel books. Story narration keeps its internal panel markers hidden.

**HTML view** (Ctrl+H) opens the book with page headings. Panel-by-panel books also have panel headings. Screen reader browse mode can navigate those headings with H, 2, and 3. Ctrl+Shift+E saves the same structured document as HTML.

## Keyboard shortcuts

In the library:

- Enter or Alt+R — read the selected book
- Alt+P or Ctrl+P — process or resume processing
- Alt+S — open Settings
- Ctrl+T — open Reading options for the selected book
- Ctrl+M — mark or unmark the selected book as finished reading
- F2 — rename the selected book
- Ctrl+, / Ctrl+. — move the selected book up / down
- Delete — remove the selected book
- Ctrl+A — select all books
- Applications key — open the context menu

In the reader:

- Page Down / Page Up — next / previous page or panel
- Ctrl+Page Down / Ctrl+Page Up — next / previous page in any mode
- Alt+P / Alt+N — previous / next
- Alt+F / Alt+L — first / last page
- Ctrl+Home / Ctrl+End — start / end of the current text control
- Alt+G or Ctrl+G — go to a page
- Ctrl+F — find text in entire-book mode
- Ctrl+Q — ask the AI about the current page
- Ctrl+R — reprocess a page, range, or the full book
- Ctrl+I — add pages to a book imported from images
- Ctrl+E — export as text
- Ctrl+H — open HTML view
- Ctrl+Shift+E — export as HTML
- Alt+C or Escape — close the reader and save the current position

## Settings

The **AI engine** tab contains the provider, model, saved API keys, pages per request, and delay between requests. Each saved key is listed by position and its last four characters. Use **Add a key**, **Edit the selected key**, and **Remove the selected key** to manage the list. A new key is added at the end. The app does not limit how many keys a service can hold, and it rotates to the next key when the current key reaches a limit.

Select **How many keys are saved** to report the number of API keys held for each service. Select **Test these keys** to check every key for the selected service and see which ones the service accepts.

The **General** tab contains:

- **Output language.** Select a language or enter one. All script content uses that language, including descriptions, dialogue, character names, and the labels for narration, sound effects, visible text, and thoughts. Label wording and character name spellings remain consistent throughout a book. Select **Original (same as the comic)** to transcribe the comic without translation.
- **Verbosity.** Concise, Detailed, or Extensive.
- **Comic type.** Manga, Manhwa or Manhua, Webtoon, or Western comic. This controls reading order and layout rules.
- **Comic-type instructions.** Instructions applied to every book of the selected type.
- **Processing and reader options.** Controls whether Reading options opens before a book's first processing, along with the default reading mode, panel labels, and update checks.

Changes to output language, verbosity, or instructions apply to newly processed pages. Use **Reprocess pages** to apply them to existing text. Change a book's script style in Reading options.

The General tab also has **Save a detailed log** and **Open the log folder**. The log records processing requests, pieces of audio, exports, and books and character banks being saved, renamed, or removed. It is off until enabled, takes effect at once, and keeps the newest five log files.

API keys are never written to the log, so a log file can be sent to someone helping with a problem. Turn logging on before reproducing the problem and off afterwards.

## Export and audio

Processed books can be exported as text, HTML, EPUB, Word, tagged PDF, or MP3. PDF export requires Microsoft Edge or Google Chrome. Audio export supports Gemini 3.8 Flash TTS, Gemini 3.8 Flash-Lite TTS, and offline Kokoro voices. Kokoro model files are downloaded on first use and stored in the app data folder.

When a command asks for a page range, the first page starts at the page you are on instead of page one. Audio does not announce page numbers by default. Select **Say the page number before each page** in the audio window to include them.

## Notes and limits

- Speaker attribution uses speech-bubble tails and the conventions of the selected comic type. Crowded or unclear pages may still be misattributed.
- If a model does not follow the required script format, select another model and reprocess the affected pages.
- API keys entered in Settings are kept in the Windows Credential Manager, encrypted for your Windows account. They stay on this computer, so a copy of your settings folder does not hold them. Keys are sent only to the selected provider. If Windows refuses to keep a key, it stays in the settings file, as in versions up to 1.1.0.
- The interface is in English so far. The output-language setting applies to processed comic text.
- CBR/RAR archives are not supported. Convert them to CBZ first.
- **Free up space** removes stored page images after a book is fully processed. Reading still works, but reprocessing and page questions require the images.

## How well it reads

Models copy the words on a page almost perfectly, but often mistake who says them. We measured fourteen
models from Anthropic and Together on pages with known answers; [the report](quality/README.md) names each
one, with its settings, results and cost.

## Translate the app

Every sentence the app shows or says is in `locale/en/`, in text files you can open in any editor. To add a language:

1. Copy the folder `locale/en` and give the copy the code of your language, such as `nl` or `ar`.
2. Translate what comes after each `=`. Leave the key before it alone, and the names between braces: `{ $title }` becomes the title of a book.
3. An `&` stands before the letter that works with Alt. Choose letters that are used once in a window.
4. Where a sentence depends on a number it has a form per plural, such as `[one]` and `*[other]`. Use the forms your language has: Arabic has six. [Project Fluent](https://projectfluent.org/fluent/guide/selectors.html) explains the format.
5. Translate `manual.html`, or leave it out to keep the English one.

A sentence you leave out is said in English, so you can do it bit by bit. The app uses your language when Windows does. `python check.py` finds mistakes.

## Run from source

```text
pip install -r requirements.txt
python main.py
```

Run every check (layout, lint, types, tests) with:

```text
pip install -r requirements-dev.txt
python check.py
```

## Licence

Accessible Manga Reader is licensed under GNU GPL version 3 or later. See [LICENSE](LICENSE).

Third-party components and their licences are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
