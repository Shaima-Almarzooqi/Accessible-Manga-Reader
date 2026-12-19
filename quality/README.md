# How well models read a comic

Which model turns a comic into text best, and what helps every model to do it better.

**This is one moment: 18 and 19 December 2026.** It is about the versions named here, on three comics of four or five
pages. Another comic, a new version of a model or a busy day at a service can turn the order around. Differences of a
few points are chance. Measure again before you build on it: see the end of this page.

## Stories

Two judges of different makers, Claude Opus 5.5 and GLM-5.4, laid 76 stories beside a list of what is on the pages:
every line with who says it, and what happens. They did not know who wrote what, and had to prove each fault with
words from the story.

*True*: how much is told right, of 100; something false costs twice as much as something left out. *Worst*: the
worst story. *Reads*: flow, voice and craft. Minutes and dollars are for 24 pages, four to a request.

| Model | True | Worst | Reads | Minutes | Price | Where, and is it open |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Opus 5.5 | 98 | 92 | 75 | 5 | $0.97 | Anthropic |
| Claude Opus 5.5, fast mode | as above | | | 3 | $2.68 | Anthropic |
| Claude Sonnet 5.5 | 95 | 89 | 60 | 6 | $0.64 | Anthropic |
| Gemini 3.6 Flash | 94 | 84 | 61 | 3.5 | free | Google |
| Gemini 3.8 Flash | 93 | 81 | 68 | 3 | free, or $0.17 | Google |
| Qwen 3.8 Max | 93 | 85 | 58 | 7 | $0.70 | Fireworks |
| Kimi K3.1 Pro, low | 92 | 74 | 67 | 5 | $0.43 | Fireworks, open |
| Kimi K3.1 Pro, medium | 92 | 74 | 67 | 9.5 | $0.69 | Fireworks, open |
| Kimi K3.1 Pro, ultra-fast | as low | | | 3 | $1.34 | Fireworks, open |
| Qwen4 Max | 90 | 77 | 65 | 6 | $0.26 | Fireworks |
| MiniMax M4, one judge | 89 | 78 | 66 | 14 | $0.40 | Fireworks |

Opus has 6 rulings and Sonnet 10; the others have 16 to 18. Google may use what you send it for free to improve its
products, and its paid price doubles on 1 January 2027.

Tried on the crime comic and left out, as they told too much wrong, left lines out or were too slow: Claude Haiku 5.5,
Command A Plus, DeepSeek V4.1 Flash and V4 Flash Vision, Ember 1, Gemma 4 31B, glimpse 1.0, GLM-5.3-Flash and FlashX,
GLM-5.4, Grok 4.7, Hy4 and Hy4 Flash, Inkling 2 Small and Mini, Kimi K3, MiniMax M3, M3.1 Flash and M4 1209, Mistral
Large 4, Muse Ember 1.1, Glimmer 30B and 1.5, Spark Open and Spark 1.3, Nemotron 3.5 Super VL, Qwen3.8 Flash, 27B and
2.4T, Step 5. Qwen3.5 9B takes no more than ten images, and Command A Plus no more than twenty.

### What helps a story

- **Sharp pages.** Shrunk from 1,660 to 1,568 pixels, Opus 5.5 took a scroll for a horn in 8 of 8. Never at the size it
  was drawn.
- **Every picture cut out, beside a small view of the page.** Two lines of people who are drawn very small went to
  somebody else in 7 of 8 tellings by Opus. With the pictures it had all sixteen speakers of that page right in 5 of 5,
  Sonnet in 4 of 4. Larger cuts helped no more, and cost twice as much.
- **Saying when a gun fires**, and how to know people who are drawn small. Kimi K3.1 Pro had made shots of blows with
  the butt in 12 of 16. At low its stories went from 63 and 81 to 81, 89 and 92.
- **Quotation marks and who speaks**, asked for in words. Open models left both out.
- **Thinking as hard as is good for a model.** GLM-5.3-Flash thinks until its tokens are gone and writes nothing, unless
  told how hard. A service can ignore a setting it does not know, so look at what it spends.

### What did not help

- Fewer pages in a request, or having a model write down first what it sees.
- A quarter of the prompt. With Gemini 3.8 Flash a little more was right, 95, but it read worse, 61.
- One model that looks and another that tells. GLM-5.3 writes well, and took over every mistake of the one that looked.
- A look at the whole comic beforehand: a mistake in that came back in the story. Afterwards it does help, below.

### A look at the whole afterwards

The app does this when a story is told: `data/prompts/check.txt`, with all pages and the whole text, answers with words
to replace. The same two judges, before and after, each model on its own stories:

| Model | True | Worst | False things in a story | Reads |
| --- | --- | --- | --- | --- |
| Claude Sonnet 5.5, 5 stories | 95 to 97 | 89 to 93 | 1.2 to 0.7 | 60 to 64 |
| Gemini 3.8 Flash, 9 stories | 93 to 95 | 81 to 85 | 1.7 to 1.1 | 68 to 68 |
| Kimi K3.1 Pro, low, 9 stories | 92 to 94 | 74 to 81 | 2.1 to 1.8 | 67 to 66 |

It finds what four pages at a time cannot show: a man in blue on the first page and in green later. It costs a third
on top. It does not make everything right, and now and then something wrong: Gemini put a camera in the other hand. It
also took a spoken line away and put it back nowhere, so the app refuses that.

## Panel by panel

Copying the words is solved. Knowing who speaks is not. *Crime Does Not Pay* 88: two pages, 28 lines, five speakers
whose names must be worked out from the talk. Three rounds, with sharp pages and their pictures. *Wrong*: somebody
else. *Misnamed*: the right person by another's name, which the pages before would have told.

| Model | Word for word | Wrong | Misnamed |
| --- | --- | --- | --- |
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

## Limits

Four American pages from the fifties, five of a webcomic and five of a manga. An AI wrote down what is on them, and
no sighted person checked it. A judge is a model too: one at a lower setting called right things wrong, so test a judge on stories
you know first.

## Do it again

Panels, against `books/`:

    python -m quality.run crime gemini-3.8-flash --size 2576 --cut --rounds 3
        --url https://generativelanguage.googleapis.com/v1beta/openai --key GEMINI_API_KEY

Stories, against `stories/`. The texts come from the app; `quality.judge` judges them:

    python -m quality.judge crime quality/out/*.txt --model claude-opus-5-5 --effort low

Results land in `quality/out/`. A new comic is a file in `books/` or `stories/`.
