# Accessible Manga Reader

A Windows app that turns comics into text for a screen reader. An AI service looks at each page, and you read who does what, who says what, captions and sounds, panel by panel or as a story. For manga, manhwa, webtoons and Western comics, from CBZ, ZIP, PDF or image files.

## Install

Download from the [latest release](../../releases), `x64` for most computers and `arm64` for Windows on ARM:

- `AccessibleMangaReader-<arch>-setup.exe` installs the app.
- `AccessibleMangaReader-<arch>.zip` runs from any folder.

The app is not code-signed. If SmartScreen warns, select **More info**, then **Run anyway**.

## Start

1. Get an API key from an AI service. [Google AI Studio](https://aistudio.google.com) gives a free one for Gemini. Claude, ChatGPT, OpenRouter and other services work too.
2. Start the app, press Alt+S, select **Add a key** and paste it.
3. Press Ctrl+O to import a comic, then Alt+P to process it.
4. Press Enter to read it.

Press F1 for the manual: every setting and key, the character bank, export to EPUB, Word, PDF and MP3, and what to do when something fails.

The same from a command prompt, without the windows: `amr "The Comic.cbz" "The Comic.txt"`. `amr --help` says what else it can do.

## API keys

A key you enter is kept in the Windows Credential Manager and sent only to its service. Without one, the app reads an environment variable: `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `FIREWORKS_API_KEY`, `TOGETHER_API_KEY`, `GROQ_API_KEY`, `MISTRAL_API_KEY`, or `CUSTOM_API_KEY` for any other address.

## Which model

The app starts with Gemini 4 Hydrogen. With a free key that costs nothing, but Google stops after so many requests a day: one or two comics, going by what others report. To read on you need a paid key, with Google or another service.

| Model | 24 pages as a story | |
| --- | --- | --- |
| Gemini 4 Hydrogen | $0.50, or free | hardly any mistakes |
| GPT-6.1 Terra | $0.20 | as few |
| Claude Opus 5.5 | $1.00 | as few, and reads a little better |
| Kimi K3.1 Pro | $0.40 | the best open model, with a bad story now and then |

Prices are those of January 2027 and can change. With Gemini, Claude and Kimi the app then checks the story as a whole, which adds about half; Settings turns that off. This was one test, on three comics in December 2026; another comic or a newer version can turn out differently. [How well models read a comic](quality/README.md) has the numbers.

## Translate

Copy `locale/en`, name the copy after your language, such as `nl`, and translate the text after each `=`. Keep the names in braces. `&` marks the Alt letter: use each once in a window. The app uses your language when Windows does, and English for what is missing. The format is [Project Fluent](https://projectfluent.org/fluent/guide/).

## Develop

```text
pip install -r requirements-dev.txt
python main.py
python check.py
```

`check.py` runs every check. [CLAUDE.md](CLAUDE.md) describes the code and its rules.

## Licence

[GPL-3.0-or-later](LICENSE). Parts by others: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
