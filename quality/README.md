# How well models read a comic

Which model turns a comic into text best, and what helps every model to do it better.

**This is one moment: 18 and 19 December 2026.** It is about the versions named here, on three comics of four or five
pages. Another comic, a new version of a model or a busy day at a service can turn the order around. Differences of a
few points are chance. Measure again before you build on it: see the end of this page.

## Stories

Two judges of different makers, Claude Opus 5.5 and GLM-5.4, laid some 115 stories beside a list of what is on the
pages: every line with who says it, and what happens. They did not know who wrote what, and had to prove each fault
with words from the story. Two or three stories of every comic per model; each comic counts the same.

*True*: how much is told right, of 100; something false costs twice as much as something left out. *Worst*: the
worst story. *Reads*: flow, voice and craft. Minutes and dollars are for 24 pages, four to a request, at the prices
that hold from January 2027. Prices change.

| Model, and how hard it thinks | True | Worst | Reads | Minutes | Price | Where, and is it open |
| --- | --- | --- | --- | --- | --- | --- |
| Gemini 4 Hydrogen, low | 99 | 92 | 69 | 2.4 | $0.42 or free | Google |
| Gemini 4 Hydrogen, medium | 98 | 87 | 69 | 3.2 | $0.50 or free | Google |
| Claude Opus 5.5, low | 99 | 95 | 74 | 4.3 | $0.88 | Anthropic |
| Claude Opus 5.5, medium | 98 | 92 | 75 | 5 | $0.97 | Anthropic |
| Claude Opus 5.5, medium, fast mode | as above | | | 3 | $1.94 | Anthropic |
| Gemini 4 Carbon, medium | 99 | 94 | 69 | 6 | $1.12 | Google |
| Gemini 4 Neon, low | 98 | 85 | 71 | 4.3 | $0.91 | Google |
| Gemini Helium, high | 98 | 89 | 63 | 6 | $0.74 or free | Google |
| Gemini Helium, low | 96 | 87 | 68 | 2.6 | $0.44 or free | Google |
| Claude Sonnet 5.5, high | 96 | 89 | 61 | 6 | $0.64 | Anthropic |
| Gemini 3.6 Flash | 94 | 84 | 61 | 2.4 | as 3.8 or free | Google |
| Qwen 3.8 Max, low | 93 | 85 | 59 | 7 | $0.70 | Fireworks |
| Gemini 3.8 Flash | 93 | 81 | 68 | 2.1 | $0.33 or free | Google |
| Kimi K3.1 Pro, low | 92 | 74 | 67 | 4.2 | $0.39 | Fireworks, open |
| Kimi K3.1 Pro, medium | 92 | 74 | 67 | 9.5 | $0.69 | Fireworks, open |
| Kimi K3.1 Pro, low, ultra-fast | as above | | | 3 | $1.34 | Fireworks, open |
| Qwen4 Max, low | 89 | 77 | 66 | 6 | $0.26 | Fireworks |
| MiniMax M4, low, one judge | 89 | 78 | 65 | 14 | $0.40 | Fireworks |
| Claude Sonnet 5.5, medium | 87 | 81 | 61 | 3.2 | $0.39 | Anthropic |

The first nine are equally good, as far as this can tell. Gemini 3.6 and 3.8 Flash were still held to 1,024 tokens of
thought. Hydrogen and Helium are what Google lets people use for free; its top model is Carbon.

Tried on the crime comic and left out, as they told too much wrong, left lines out or were too slow: Claude Haiku 5.5,
Command A Plus, DeepSeek V4.1 Flash and V4 Flash Vision, Ember 1, Gemini 3.1 Pro and 3.5 Flash-Lite, Gemma 4 31B,
glimpse 1.0, GLM-5.3-Flash and FlashX, GLM-5.4, Grok 4.7, Hy4 and Hy4 Flash, Inkling 2 Small and Mini, Kimi K3,
MiniMax M3, M3.1 Flash and M4 1209, Mistral Large 4, Muse Ember 1.1, Glimmer 30B and 1.5, Spark Open and Spark 1.3,
Nemotron 3.5 Super VL, Qwen3.8 Flash, 27B and 2.4T, Step 5. Qwen3.5 9B takes no more than ten images, and Command A
Plus no more than twenty.

### OpenAI beside Gemini

Told by the app itself through OpenRouter, up to five pages in a request, and judged by GLM-5.4 and Kimi K3.1 Pro. So
these numbers go beside each other and not beside those above. The crime comic was told twice, the others once; Haiku
only told two of the three, once. *Speakers*: lines with the right one, panel by panel, of 43 in the crime comic and 32 in
*Pepper*, where five are in two balloons and never count.

| Model, and how hard it thinks | True | Worst | Reads | Speakers | Minutes | Price |
| --- | --- | --- | --- | --- | --- | --- |
| GPT-6.1 Terra, medium | 99 | 97 | 75 | 42, 25 | 4.6 | $0.17 |
| GPT-6.2 Sol, medium | 99 | 96 | 78 | 43, 27 | 4.0 | $0.36 |
| GPT-6.1 Terra, high | 98 | 96 | 77 | 42, 26 | | |
| Gemini 4 Hydrogen, medium | 97 | 92 | 80 | 43, 28 | 3.9 | $0.59 or free |
| GPT-6.1 Terra, low | 97 | 87 | 78 | 42, 26 | 4.1 | $0.16 |
| GPT-6 Luna, medium | 76 | 74 | 64 | 30, 22 | 4.0 | $0.02 |
| GPT-6 Luna, high | 71 | 56 | 65 | 32, 24 | | |
| Claude Haiku 5.5, medium | 55 | 36 | 59 | | | |

The first five are equally good, as far as this can tell. Thinking harder brought nothing. Minutes and dollars are those of
the crime comic, where a story is longer than most. GPT-6.3 Astra, at four times the price of Sol, was not tried. The GPT-6
models take no temperature.

### What helps a story

- **Sharp pages.** Shrunk from 1,660 to 1,568 pixels, Opus 5.5 took a scroll for a horn in 8 of 8. Never at the size it
  was drawn.
- **Every picture cut out, beside a small view of the page.** Two lines of people who are drawn very small went to
  somebody else in 7 of 8 tellings by Opus. With the pictures it had all sixteen speakers of that page right in 5 of 5,
  Sonnet in 4 of 4. Larger cuts helped no more, and cost twice as much.
- **Saying when a gun fires**, and how to know people who are drawn small. Kimi K3.1 Pro had made shots of blows with
  the butt in 12 of 16. At low its stories went from 63 and 81 to 81, 89 and 92.
- **Quotation marks and who speaks**, asked for in words. Open models left both out.
- **Thinking as hard as is good for a model.** Sonnet 5.5 gets worse with less, Opus 5.5 and Hydrogen do not.
  GLM-5.3-Flash thinks until its tokens are gone and writes nothing, unless told how hard. A service can ignore a
  setting it does not know, so look at what it spends.

### What did not help

- Fewer pages in a request, or having a model write down first what it sees.
- Another temperature. Claude refuses it and Google says its new models ignore it. Kimi K3.1 Pro had 87 at 0.2 and 0.6
  and 81 at 1.0, on three stories each: that can be chance.
- A quarter of the prompt. With Gemini 3.8 Flash a little more was right, 95, but it read worse, 61.
- One model that looks and another that tells. GLM-5.3 writes well, and took over every mistake of the one that looked.
- A look at the whole comic beforehand: a mistake in that came back in the story. Afterwards it does help, below.

### A look at the whole afterwards

The app does this when a story is told: `data/prompts/check.txt`, with all pages and the whole text, answers with words
to replace. The same two judges, before and after, each model on its own stories:

| Model | True | Worst | False things in a story | Reads |
| --- | --- | --- | --- | --- |
| Gemini 4 Hydrogen, medium, 9 stories | 98 to 99 | 87 to 94 | 0.6 to 0.2 | 69 to 69 |
| Claude Sonnet 5.5, 5 stories | 95 to 97 | 89 to 93 | 1.2 to 0.7 | 60 to 64 |
| Gemini 3.8 Flash, low, 9 stories | 93 to 96 | 81 to 87 | 1.7 to 1.1 | 68 to 67 |
| Kimi K3.1 Pro, low, 9 stories | 92 to 94 | 74 to 81 | 2.1 to 1.8 | 67 to 66 |

It finds what four pages at a time cannot show: a man in blue on the first page and in green later. It costs half to
two thirds on top: 24 pages with their pictures are 171,000 tokens. It does not make everything right, and now and
then something wrong: Gemini put a camera in the other hand. It also took a spoken line away and put it back nowhere,
so the app refuses that.

## Panel by panel

Copying the words is solved. Knowing who speaks is not. *Crime Does Not Pay* 88: two pages, 28 lines, five speakers
whose names must be worked out from the talk. Three rounds, with sharp pages and their pictures. *Wrong*: somebody
else. *Misnamed*: the right person by another's name, which the pages before would have told.

| Model | Word for word | Wrong | Misnamed |
| --- | --- | --- | --- |
| Gemini 4 Hydrogen, medium | 28, 28, 28 | 0, 0, 0 | 7, 7, 7 |
| DeepSeek V4.1 Flash | 26, 26, 28 | 0, 0, 1 | 7, 7, 7 |
| Gemini 3.8 Flash | 28, 28, 28 | 1, 2, 3 | 7, 7, 7 |
| Gemini 3.6 Flash | 28, 28, 28 | 1, 3, 3 | 7, 6, 7 |
| Kimi K3.1 Pro, low | 28, 28, 28 | 1, 3, 4 | 0, 7, 7 |
| Haiku 5.5, medium | 27, 28, 28 | 2, 3, 4 | 7, 7, 0 |
| Muse Spark Open, low | 28, 28, 28 | 4, 4, 4 | 7, 6, 6 |
| Sonnet 5.5, low | 28, 28, 28 | 3, 6, 10 | 7, 7, 7 |

A cast list, five lines about who is in the story, helps more than a better model: it took Haiku 5.5 from 58% to 93% of
the speakers. That was before the pictures went along.

An easy page proves nothing: on *My Secret Marriage* 8 nearly every model had nine of ten speakers right.

The app itself, with one page in a request, on four pages of the same comic and five of *Pepper & Carrot*. Lines with
the right speaker in three rounds, without and with the end of the page before:

| Model | Crime, of 129 | Pepper, of 96 | First lines of a page |
| --- | --- | --- | --- |
| Kimi K3.1 Pro, low | 114, 114 | 74, 77 | 30, 30 of 30 |
| DeepSeek V4.1 Flash, low | 107, one round only | 55, 56 | 3, 6 of 9 |

A good model hardly needs it. A lesser one no longer calls the mayor, who speaks from outside the picture, a voice. Five
lines of *Pepper* are in two balloons and never count here.

## Pictures of people

For a character bank a model points out who is where, and the app cuts that out. Kimi K3.1 Pro and DeepSeek V4.1 Flash
did so twice for the six people of two comics: 49 pictures, and none of somebody else. One shows a man from behind and
one only the paws of a cat.

## Names and colours

Kimi K3.1 Pro and DeepSeek V4.1 Flash, three times each. Names that the reader gives are used from the first page, also
before the story gives them. Asked to wait for the story, neither used one too early. On a page without colour neither
made one up, though the prompt says that Western comics usually have it.

## Limits

Four American pages from the fifties, five of a webcomic and five of a manga. An AI wrote down what is on them, and no
sighted person checked it. A judge is a model too: one at a lower setting called right things wrong, so test a judge
on stories you know first.

## Do it again

Panels, against `books/`:

    python -m quality.run crime gemini-4-hydrogen --effort medium --size 2576 --cut --rounds 3
        --url https://generativelanguage.googleapis.com/v1beta/openai --key GEMINI_API_KEY

Stories, against `stories/`, with two judges:

    python -m quality.judge crime quality/out/*.txt --model claude-opus-5-5 --effort low

The app does the telling too, and counts who speaks when it goes panel by panel:

    python -m quality.tell crime moonshotai/Kimi-K3.1-Pro --per 1 --rounds 3
    python -m quality.tell crime moonshotai/Kimi-K3.1-Pro --style story

Results land in `quality/out/`. A new comic is a file in `books/` or `stories/`.
