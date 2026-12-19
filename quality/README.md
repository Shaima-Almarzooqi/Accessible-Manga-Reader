# How well models read a comic

Measured on 18 and 19 December 2026, on four or five pages each of three comics. Another comic or a new version can turn
the order around, and a few points are chance. No sighted person checked what is on the pages: an AI wrote that down.

## Stories

Two judges of different makers, Claude Opus 5.5 and GLM-5.4, laid two or three stories per comic and model beside a list
of what is on the pages, without knowing who wrote them.

*True*: how much is told right, of 100; something false costs twice as much as something left out. *Worst*: the worst
story. *Reads*: flow, voice and craft. Minutes and dollars are for 24 pages, at the prices of January 2027. Prices change.

| Model, and how hard it thinks | True | Worst | Reads | Minutes | Price |
| --- | --- | --- | --- | --- | --- |
| Gemini 4 Hydrogen, low | 99 | 92 | 69 | 2.4 | $0.42 or free |
| Gemini 4 Hydrogen, medium | 98 | 87 | 69 | 3.2 | $0.50 or free |
| Claude Opus 5.5, low | 99 | 95 | 74 | 4.3 | $0.88 |
| Claude Opus 5.5, medium | 98 | 92 | 75 | 5 | $0.97 |
| Claude Opus 5.5, medium, faster answers | as above | | | 3 | $1.94 |
| Gemini 4 Carbon, medium | 99 | 94 | 69 | 6 | $1.12 |
| Gemini 4 Neon, low | 98 | 85 | 71 | 4.3 | $0.91 |
| Gemini Helium, low | 96 | 87 | 68 | 2.6 | $0.44 or free |
| Claude Sonnet 5.5, high | 96 | 89 | 61 | 6 | $0.64 |
| Gemini 3.8 Flash | 93 | 81 | 68 | 2.1 | $0.33 or free |
| Kimi K3.1 Pro, low, open | 92 | 74 | 67 | 4.2 | $0.39 |
| Kimi K3.1 Pro, low, ultra-fast at Fireworks | as above | | | 3 | $1.34 |
| Qwen4 Max, low | 89 | 77 | 66 | 6 | $0.26 |

OpenAI later, through OpenRouter, with GLM-5.4 and Kimi K3.1 Pro as judges and one or two stories per comic. These
numbers go beside each other, not beside those above. *Speakers*: lines with the right one, panel by panel, of 43 in one
comic and 32 in another, where five are in two balloons and hardly ever count.

| Model, and how hard it thinks | True | Worst | Reads | Speakers | Minutes | Price |
| --- | --- | --- | --- | --- | --- | --- |
| GPT-6.1 Terra, medium | 99 | 97 | 75 | 42, 25 | 4.6 | $0.17 |
| GPT-6.2 Sol, medium | 99 | 96 | 78 | 43, 27 | 4.0 | $0.36 |
| Gemini 4 Hydrogen, medium | 97 | 92 | 80 | 43, 28 | 3.9 | $0.59 or free |
| GPT-6 Luna, medium | 76 | 74 | 64 | 30, 22 | 4.0 | $0.02 |
| Claude Haiku 5.5, medium, two comics | 55 | 36 | 59 | | | |

Terra and Luna did no better when they thought harder.

Left out, as they told too much wrong, left lines out or were too slow: Command A Plus, DeepSeek V4.1 Flash, Gemini 3.5
Flash-Lite, Gemma 4 31B, glimpse 1.0, GLM-5.3-Flash, Grok 4.7, Hy4, Inkling 2, Kimi K3, MiniMax M3.1 and M4, Mistral Large
4, Muse Ember, Glimmer and Spark, Nemotron 3.5 Super VL, Qwen3.8, Step 5. Fable 5.2 and GPT-6.3 Astra cost too much to
try.

## What helps

- **Sharp pages.** Shrunk from 1,660 to 1,568 pixels, Opus 5.5 took a scroll for a horn in 8 of 8.
- **Every picture cut out, beside a small view of the page.** Lines of people who are drawn very small went to somebody
  else in 7 of 8 tellings by Opus, and in none of 5 with the pictures.
- **Asking in words** for quotation marks and for who speaks, and saying when a gun fires.
- **Thinking as hard as is good for a model.** Sonnet 5.5 gets worse with less. GLM-5.3-Flash thinks until its tokens are
  gone, unless told how hard.
- **A look at the whole story afterwards**, with all the pages: `data/prompts/check.txt`. False things in a story went
  from 0.6 to 0.2 with Hydrogen, 1.2 to 0.7 with Sonnet and 2.1 to 1.8 with Kimi. It costs half to two thirds more. Once
  it took a spoken line away, so the app refuses that.
- **The end of the page before**, for a lesser model that reads panel by panel: DeepSeek V4.1 Flash had 6 instead of 3 of
  9 first lines right.
- **A cast list**: five lines about who is in the story took Haiku 5.5 from 58% to 93% of the speakers. The app does not
  do this yet.

Fewer pages in a request, another temperature, a shorter prompt for stories, a look at the whole beforehand, and one model
that looks with another that tells did not help.

## Panel by panel

Copying the words is solved, knowing who speaks is not. Two pages with 28 lines, whose speakers must be worked out from the
talk, three rounds. Lines that went to somebody else:

| Model | Wrong |
| --- | --- |
| Gemini 4 Hydrogen, medium | 0, 0, 0 |
| DeepSeek V4.1 Flash | 0, 0, 1 |
| Kimi K3.1 Pro, low | 1, 3, 4 |
| Haiku 5.5, medium | 2, 3, 4 |
| Sonnet 5.5, low | 3, 6, 10 |

## Characters

Kimi K3.1 Pro and DeepSeek V4.1 Flash cut 49 pictures for a character bank, and none was of somebody else. Asked to wait
with a name until the story gives it, neither used one too early. Neither made up a colour on a page without any.

## Do it again

Panels, against `books/`:

    python -m quality.run crime gemini-4-hydrogen --effort medium --size 2576 --cut --rounds 3
        --url https://generativelanguage.googleapis.com/v1beta/openai --key GEMINI_API_KEY

Told by the app itself:

    python -m quality.tell crime moonshotai/Kimi-K3.1-Pro --per 1 --rounds 3
    python -m quality.tell crime moonshotai/Kimi-K3.1-Pro --style story

Stories, against `stories/`. Use two judges, and test a judge first on stories you know:

    python -m quality.judge crime quality/out/*.txt --model claude-opus-5-5 --effort low

Results land in `quality/out/`. A new comic is a file in `books/` or `stories/`.
